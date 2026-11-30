#!/usr/bin/env python3
"""private-forbidden-patterns.sh 의 검사 본체.

stdin 으로 PreToolUse hook JSON 을 받아 금지 패턴을 검사한다.
위반 발견 시 stderr 안내 + exit 2, 아니면 exit 0.
기준: rules/private-be-code-convention.md · rules/private-fe-convention.md
"""
import json
import hashlib
import re
import sys

data = json.load(sys.stdin)
tool_input = data.get("tool_input", {})
file_path = tool_input.get("file_path") or tool_input.get("path") or ""

# 검사 대상 텍스트: Write=content, Edit=new_string, MultiEdit=edits[].new_string
texts = []
if tool_input.get("content"):
    texts.append(tool_input["content"])
if tool_input.get("new_string"):
    texts.append(tool_input["new_string"])
for edit in tool_input.get("edits", []) or []:
    if edit.get("new_string"):
        texts.append(edit["new_string"])
if not texts:
    sys.exit(0)

# (rule_id, regex, 대체 안내)
KT_RULES = [
    ("no-jpa-query", re.compile(r"@Query\("),
     "QueryDSL CustomImpl 사용 (비관적 락 @Lock+@Query 는 private-allow:no-jpa-query)"),
    ("no-lob", re.compile(r"@Lob\b"), "@Type(JsonStringType::class) + data class"),
    ("no-local-datetime", re.compile(r"\bLocalDateTime\b"), "ZonedDateTime 으로 통일"),
    ("no-instant", re.compile(r"\bjava\.time\.Instant\b|:\s*Instant\b"), "ZonedDateTime 으로 통일"),
    ("no-clock-injection",
     re.compile(r"(val|var)\s+\w*[Cc]lock\s*:\s*Clock\b|\bjava\.time\.Clock\b"),
     "Clock 빈 주입 금지 — 캡슐화 메서드 내부에서 ZonedDateTime.now() 해결"),
    ("no-double-bang", re.compile(r"!!(?![=!])"), "requireNotNull() / ?: / ?.let"),
    ("no-optional-return", re.compile(r"\bOptional<|\bjava\.util\.Optional\b"),
     "Kotlin nullable(T?) 사용 — Optional 반환 금지 (Spring Data 파생 쿼리는 Impl에서 즉시 언랩)"),
    ("no-consumer-record", re.compile(r"ConsumerRecord<\s*String\s*,\s*String\s*>"),
     "DTO 직접 매핑 + JsonDeserializer"),
]
TS_RULES = [
    ("no-any", re.compile(r":\s*any\b|\bas\s+any\b|<any>|\bany\[\]"),
     "unknown + 타입 좁히기 / 제네릭"),
    ("no-hardcoded-color", re.compile(r"['\"]#[0-9a-fA-F]{3,8}['\"]|rgba?\("),
     "시맨틱 테마 토큰 사용 (라이트/다크 모드 의무)"),
]

if re.search(r"\.(kt|kts)$", file_path):
    rules = list(KT_RULES)
    is_kt_test = bool(re.search(r"/src/test/|Test\.kt$|Spec\.kt$", file_path))
    if is_kt_test:
        # 신규 테스트는 Kotest 강제 — JUnit(@RunWith/SpringRunner/org.junit) 금지
        rules.append((
            "no-junit",
            re.compile(r"import\s+org\.junit|@RunWith\b|\bSpringRunner\b"),
            "Kotest(BehaviorSpec/DescribeSpec/FunSpec) 사용 — 신규 테스트에 JUnit 금지",
        ))
    else:
        # 레이어 의존 방향 강제 — 선례(기존 코드)가 위반해도 따르지 않고 컨벤션 우선
        if re.search(r"/domain/", file_path):
            rules.append((
                "no-infra-in-domain",
                re.compile(r"import\s+[\w.]+\.infrastructure\."),
                "domain 레이어는 infrastructure import 금지 — domain interface(Repository/Gateway) 사용",
            ))
        if re.search(r"/application/", file_path):
            rules.append((
                "no-infra-in-application",
                re.compile(r"import\s+[\w.]+\.infrastructure\."),
                "application 레이어는 infrastructure import 금지 — domain interface 사용",
            ))
        if re.search(r"Repository\w*\.kt$", file_path):
            rules.append((
                "no-transactional-in-repository",
                re.compile(r"@Transactional\b"),
                "@Transactional 은 UseCase 에만 선언 — Repository 금지",
            ))
elif re.search(r"\.(ts|tsx|jsx)$", file_path):
    is_test = ".test." in file_path or ".spec." in file_path or "__tests__" in file_path
    # 테스트 파일은 색 규칙 제외 (mock 데이터 등), any 금지는 유지
    rules = [r for r in TS_RULES if r[0] == "no-any"] if is_test else TS_RULES
elif file_path.endswith(".sql"):
    rules = []
else:
    sys.exit(0)

def kotlin_code(source):
    """주석·문자열을 공백 처리하되 줄 위치는 유지한다. 중첩 주석을 처리한다."""
    out = list(source)
    i = 0
    while i < len(source):
        start = i
        if source.startswith('//', i):
            end = source.find('\n', i)
            i = len(source) if end < 0 else end
        elif source.startswith('/*', i):
            depth = 1
            i += 2
            while i < len(source) and depth:
                if source.startswith('/*', i):
                    depth += 1
                    i += 2
                elif source.startswith('*/', i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
        elif source.startswith('"""', i):
            end = source.find('"""', i + 3)
            i = len(source) if end < 0 else end + 3
        elif source[i] in ('"', "'"):
            quote = source[i]
            i += 1
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                elif source[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
        else:
            i += 1
            continue
        for pos in range(start, min(i, len(source))):
            if source[pos] != '\n':
                out[pos] = ' '
    return ''.join(out)


def sql_code(source):
    """SQL 따옴표와 주석을 한 번에 마스킹한다.

    작은/큰/백틱 따옴표의 겹따옴표·백슬래시 이스케이프, 비중첩 블록 주석,
    -- 행 주석과 CR/LF 경계를 지원한다. 미종결 영역은 입력 끝까지 가린다.
    동적 SQL 해석이나 SQL 모드별 문법 판별은 하지 않는다.
    """
    out = list(source)
    i = 0
    while i < len(source):
        start = i
        if source.startswith('--', i):
            while i < len(source) and source[i] not in '\r\n':
                i += 1
        elif source.startswith('/*', i):
            end = source.find('*/', i + 2)
            i = len(source) if end < 0 else end + 2
        elif source[i] in ("'", '"', '`'):
            quote = source[i]
            i += 1
            while i < len(source):
                if source[i] == "\\":
                    i += 2
                elif source[i] == quote:
                    i += 1
                    if i < len(source) and source[i] == quote:
                        i += 1
                    else:
                        break
                else:
                    i += 1
        else:
            i += 1
            continue
        for pos in range(start, min(i, len(source))):
            if source[pos] not in '\r\n':
                out[pos] = ' '
    return ''.join(out)


def criteria_and_value_status(source, code, metadata):
    """유한 lexical 판정과 승인 역할 입력의 보류만 수행한다. Kotlin AST가 아니다."""
    criteria = r'\b(?:jakarta|javax)\s*\.\s*persistence\s*\.\s*criteria\s*\.'
    identifier = r'[A-Za-z_][A-Za-z0-9_]*'
    violation = False
    hold = bool(re.search(r'\btypealias\b', code))
    for match in re.finditer(criteria, code):
        end = code.find('\n', match.end())
        tail = code[match.end():end if end >= 0 else len(code)]
        prefix = code[code.rfind('\n', 0, match.start()) + 1:match.start()]
        if prefix.strip() == 'import':
            valid = re.fullmatch(r'(?:' + identifier + r'|\*)(?:\s+as\s+' + identifier + r')?\s*;?\s*', tail)
        else:
            token = re.match(r'[^\s.,;:()<>?=]+', tail)
            valid = token and re.fullmatch(identifier, token.group())
        if valid:
            violation = True
        else:
            hold = True
    if metadata:
        if not isinstance(metadata, dict) or metadata.get('file_sha256') != hashlib.sha256(source.encode()).hexdigest():
            return violation, True
        roles, types = metadata.get('roles'), metadata.get('types')
        if not isinstance(roles, dict) or not isinstance(types, dict):
            return violation, True
        package = re.search(r'(?m)^\s*package\s+([A-Za-z_][A-Za-z0-9_.]*)', code)
        prefix = package.group(1) + '.' if package else ''
        classes = re.findall(r'\b(?:class|object)\s+(' + identifier + ')', code)
        selected = [roles.get(prefix + name) for name in classes]
        hold |= not selected or any(role != 'DomainService' for role in selected)
    return violation, hold


violations = []
manual_hold = False
if file_path.endswith('.sql'):
    for source in texts:
        code = sql_code(source)
        if re.search(r'\b(?:CREATE|ALTER)\b[^;]*\bCHECK\s*\(', code, re.I) or re.search(r'\bCREATE\s+(?:OR\s+REPLACE\s+)?PROCEDURE\b', code, re.I):
            violations.append(('no-db-business-constraint', '비즈니스 규칙은 Domain/UseCase/이벤트 핸들러 검증과 테스트로 이관; DROP CHECK 정리는 허용', 'CHECK 또는 procedure 생성'))
if file_path.endswith(('.kt', '.kts')):
    for source in texts:
        code = kotlin_code(source)
        criteria_violation, hold = criteria_and_value_status(
            source, code, data.get('load_contract', tool_input.get('load_contract')))
        manual_hold |= hold
        if criteria_violation:
            violations.append(('no-jpa-criteria', 'JPA Repository 또는 QueryDSL 사용', 'Criteria API'))
        body = re.sub(r'(?m)^\s*(?:import|package)\s+[^\n;]+;?', '', code)
        # 식별자를 통째로 토큰화하고 앞선 토큰이 점이면 패키지 시작이 아닌 수신 객체의 속성이다.
        # 소문자 단일 멤버 호출(kotlin.setSrcDirs)은 패키지 경로로 보지 않는다.
        tokens = re.findall(r'[^\W\d]\w*|\d+|[^\s]', body)
        roots = {'org', 'com', 'jakarta', 'java', 'javax', 'kotlin', 'kotlinx'}
        has_fqcn = False
        for index, token in enumerate(tokens):
            if token not in roots or index + 2 >= len(tokens):
                continue
            previous = tokens[index - 1] if index else ''
            if previous == '.':
                continue
            member = tokens[index + 2]
            if tokens[index + 1] == '.' and (member[0].isupper() or
                    (member.isidentifier() and index + 3 < len(tokens) and tokens[index + 3] == '.')):
                has_fqcn = True
                break
        if has_fqcn:
            violations.append(('no-body-fqcn', '본문에서는 import 또는 명시적 alias 사용', '본문 패키지 참조'))
        classes = re.findall(r'\b(?:class|object)\s+(\w+)', body)
        filters = any(name.endswith('Filter') for name in classes)
        if filters and any(name.endswith('Controller') for name in classes):
            violations.append(('separate-filter', 'Filter는 Controller와 별도 파일로 분리', '동일 파일 선언'))
        if filters and '/presentation/' not in file_path:
            violations.append(('filter-presentation', 'Filter는 presentation에 배치', file_path))
        if not is_kt_test and re.search(r'\b(?:JdbcTemplate|NamedParameterJdbcTemplate)\b', code):
            if re.search(r'\.\s*(?:query\w*|execute|update)\s*\(', body):
                violations.append(('no-ordinary-jdbc', '일반 CRUD는 Spring Data JPA/QueryDSL 사용; batchUpdate도 bulk 근거 수동 확인 필수', 'JdbcTemplate 파일의 조회·단건 실행'))
for text in texts:
    for line in text.splitlines():
        if "private-allow:" in line:
            continue  # 라인 단위 명시적 우회 (감사 대상)
        for rule_id, pattern, guide in rules:
            if pattern.search(line):
                violations.append((rule_id, guide, line.strip()[:100]))

if not violations:
    if manual_hold:
        sys.stderr.write('MANUAL_HOLD: 승인 역할/타입/전체 파일을 수동 확인한다. 자동 exit3을 덮어쓰지 않는다.\n')
    sys.exit(3 if manual_hold else 0)

seen = set()
lines = []
for rule_id, guide, snippet in violations:
    key = (rule_id, snippet)
    if key in seen:
        continue
    seen.add(key)
    lines.append(f"  [{rule_id}] {snippet}\n    → 대체: {guide}")

sys.stderr.write(
    "🛑 [private] 금지 패턴 차단 — 작성하려는 내용이 개인 컨벤션을 위반합니다.\n\n"
    + f"파일: {file_path}\n"
    + "\n".join(lines)
    + "\n\n기준 문서: ~/.claude/rules/private-be-code-convention.md · private-fe-convention.md\n"
    + "정당한 예외라면 해당 라인에 `// private-allow:<rule-id>` 주석을 붙여 재시도하세요 (감사 대상).\n"
)
sys.exit(2)
