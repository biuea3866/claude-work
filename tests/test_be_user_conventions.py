import json
import pathlib
import subprocess
import unittest

from provider_isolation import install
PROVIDER_GUARD = install()

ROOT = pathlib.Path(__file__).resolve().parents[1]


class UserConventionTests(unittest.TestCase):
    def check(self, source, expected, path='/app/src/main/presentation/RuntimeController.kt'):
        result = subprocess.run(['python3', str(ROOT / 'hooks/lib/private-forbidden-patterns.py')], input=json.dumps({'tool_input': {'file_path': path, 'content': source}}), text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr)

    def test_actual_be01_and_gradle_files(self):
        fixtures = json.loads((ROOT / 'tests/fixtures/be_fqcn_actual.json').read_text())
        for fixture in fixtures:
            with self.subTest(path=fixture['path']):
                self.check(fixture['source'], 0, '/app/' + fixture['path'])

    def test_class_literal_java_property(self):
        for expression in ('BootstrapApplication::class.java.classLoader',
                           'Connection::class.java.classLoader',
                           'Connection :: class \n . java \n . classLoader',
                           'receiver . java . classLoader',
                           'receiver?.java.classLoader',
                           'myjava.classLoader', 'αjava.classLoader'):
            with self.subTest(expression=expression):
                self.check('val loader = ' + expression, 0)

    def test_gradle_source_set_property(self):
        self.check('sourceSets { main { kotlin.setSrcDirs(listOf("src/main/kotlin")) } }', 0,
                   '/app/build.gradle.kts')

    def test_fqcn_expression_boundaries(self):
        for expression in ('java.util.UUID.fromString(value)',
                           '@org.springframework.context.annotation.Configuration',
                           'com.example.Type()', 'jakarta.servlet.Filter::class',
                           'java \n . util . UUID', 'kotlin.String',
                           'Connection::class.java.classLoader; java.util.UUID',
                           'call(java.util.UUID)', 'val x: java.util.UUID',
                           'return java.util.UUID.randomUUID()', 'throw com.example.Error()'):
            with self.subTest(expression=expression):
                self.check(expression, 2)

    def test_body_fqcn(self):
        for root in ('org.example.Type', 'com.example.Type', 'jakarta.servlet.Filter', 'java.lang.String'):
            with self.subTest(root=root):
                self.check('val value: ' + root, 2)

    def test_import_alias_and_literals(self):
        self.check('package com.example\nimport org.example.Type as Alias\n// java.lang.String\n/* com.example.Type */\nval sql = "SELECT com.table FROM org.table"\nval value: Alias', 0)

    def test_nested_comment_and_raw_string(self):
        self.check('/* 외부 /* 내부 */ java.lang.String */\nval sql = """select com.table"""', 0)

    def test_filter_controller(self):
        self.check('class RuntimeController {}\nclass RuntimeTransportFilter {}', 2)

    def test_separate_filter(self):
        self.check('class RuntimeTransportFilter {}', 0, '/app/src/main/presentation/RuntimeTransportFilter.kt')

    def test_ordinary_jdbc(self):
        self.check('import org.springframework.jdbc.core.JdbcTemplate\nclass RuntimeJpaRepository(val jdbc: JdbcTemplate) { fun read() = jdbc.queryForList("SELECT * FROM runtime") }', 2)

    def test_bulk_boundary(self):
        self.check('import org.springframework.jdbc.core.JdbcTemplate\nclass Bulk(val jdbc: JdbcTemplate) { fun insert() = jdbc.batchUpdate("INSERT INTO runtime VALUES (?)") }', 0)

    def test_schema_test_raw_jdbc(self):
        self.check('import java.sql.DriverManager\nval connection = DriverManager.getConnection(url)\nval rows = connection.createStatement().executeQuery("SELECT * FROM information_schema.columns")', 0, '/app/src/test/SchemaSpec.kt')

    def test_sql_comment_literal_boundary(self):
        self.check("CREATE TABLE runtime (id INT COMMENT '식별자 -- 설명', status VARCHAR(20) CHECK (status IN (1,2)));", 2, '/app/V1.sql')

    def test_sql_lexical_boundaries(self):
        for literal in ("'설명 -- CHECK (x)'", "'설명 /* CHECK (x) */'", "'설명 '' -- CHECK (x)'", "'설명 \\' -- CHECK (x)'", '\"설명 -- CHECK (x)\"', "`설명 -- CHECK (x)`"):
            with self.subTest(literal=literal):
                self.check('CREATE TABLE t (x INT COMMENT ' + literal + ');', 0, '/app/V1.sql')
                self.check('CREATE TABLE t (x INT COMMENT ' + literal + ', y INT CHECK (y>0));', 2, '/app/V1.sql')
        for newline in ('\n', '\r', '\r\n'):
            self.check('-- CHECK (ignored)' + newline + 'ALTER TABLE t ADD CHECK (x>0);', 2, '/app/V1.sql')
            self.check('CREATE TABLE t (x INT); -- CHECK (ignored)' + newline, 0, '/app/V1.sql')
        self.check('/* CHECK (ignored) -- */ CREATE TABLE t (x INT);', 0, '/app/V1.sql')
        self.check('/* CHECK (ignored) -- */ ALTER TABLE t ADD CHECK (x>0);', 2, '/app/V1.sql')

    def test_sql_business_constraints(self):
        for sql in ('CREATE TABLE runtime (status varchar(20) CHECK (status IN (1, 2)))', 'ALTER TABLE runtime ADD CONSTRAINT valid_status CHECK (status > 0)', 'CREATE PROCEDURE validate_runtime() BEGIN SELECT 1; END'):
            self.check(sql, 2, '/app/db/migration/V2.sql')
        for sql in ('ALTER TABLE runtime DROP CHECK valid_status', '-- CHECK 금지 정리\nALTER TABLE runtime ADD UNIQUE (id)', "COMMENT ON TABLE runtime IS 'CHECK 설명'"):
            self.check(sql, 0, '/app/db/migration/V3.sql')




class LoadContractLexicalTests(unittest.TestCase):
    def invoke(self, source, metadata=None, path='/app/src/main/domain/Amount.kt'):
        payload = {'tool_input': {'file_path': path,
                                  'content': source}, 'load_contract': metadata or {}}
        return subprocess.run(['python3', str(ROOT / 'hooks/lib/private-forbidden-patterns.py')],
                              input=json.dumps(payload), text=True, capture_output=True)

    def test_normative_ids_registered_once_in_forbidden_table(self):
        rule = (ROOT / 'rules/private-be-code-convention.md').read_text()
        for identity in ('no-jpa-criteria', 'pure-value-no-io'):
            with self.subTest(identity=identity):
                rows = [line for line in rule.splitlines()
                        if line.startswith('| ' + identity + ' |')]
                self.assertEqual(len(rows), 1)
                self.assertIn('#criteria-api와-값-객체의-경계', rows[0])

    def test_criteria_imports_alias_wildcard_and_fqcn(self):
        for source in ('import jakarta.persistence.criteria.CriteriaBuilder',
                       'import javax.persistence.criteria.CriteriaBuilder as Builder',
                       'import jakarta.persistence.criteria.*',
                       'val value: jakarta.persistence.criteria.CriteriaBuilder'):
            with self.subTest(source=source):
                self.assertEqual(self.invoke(source).returncode, 2)

    def test_querydsl_custom_criteria_comments_and_strings_allowed(self):
        for source in ('import com.querydsl.core.types.Predicate', 'class Criteria',
                       '// import jakarta.persistence.criteria.CriteriaBuilder',
                       'val text = "jakarta.persistence.criteria.CriteriaBuilder"'):
            with self.subTest(source=source):
                self.assertEqual(self.invoke(source).returncode, 0)

    def test_pure_value_always_manual_hold(self):
        source = 'package example\ndata class Amount(val amount: Long) { fun save() = amount + 1 }'
        import hashlib
        metadata = {'file_sha256': hashlib.sha256(source.encode()).hexdigest(),
                    'roles': {'example.Amount': 'VO'}, 'types': {}}
        self.assertEqual(self.invoke(source, metadata).returncode, 3)

    def test_value_io_receivers_remain_manual_hold(self):
        import hashlib
        for kind in ('repository', 'gateway', 'network', 'file'):
            source = 'package example\nclass Amount(val receiver: Receiver) { fun persist() = receiver.save() }'
            metadata = {'file_sha256': hashlib.sha256(source.encode()).hexdigest(),
                        'roles': {'example.Amount': 'Request' if kind == 'gateway' else 'Prepared'},
                        'types': {'example.Receiver': kind}}
            with self.subTest(kind=kind):
                self.assertEqual(self.invoke(source, metadata).returncode, 3)

    def test_manual_allow_record_never_overwrites_automatic_hold(self):
        import hashlib
        import tempfile
        source = 'package example\ndata class Amount(val amount: Long) { fun save() = amount + 1 }'
        sha = hashlib.sha256(source.encode()).hexdigest()
        metadata = {'file_sha256': sha, 'roles': {'example.Amount': 'VO'}, 'types': {}}
        record = {'reviewer': 'fixture-reviewer', 'file_sha256': sha,
                  'role_evidence': 'example.Amount=VO', 'type_evidence': 'Long=pure',
                  'verdict': 'ALLOW', 'reason': '순수 계산만 수행'}
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / 'Amount.kt'
            path.write_text(source)
            (path.parent / 'manual-review.json').write_text(json.dumps(record))
            self.assertEqual(self.invoke(source, metadata, str(path)).returncode, 3)

    def test_nested_extension_and_callback_values_stay_manual(self):
        import hashlib
        for body in ('class Amount { class Nested { fun save() = 1 } }',
                     'fun Amount.persist() = repository.save()',
                     'class Amount(val action: () -> Unit) { fun run() = action() }'):
            source = 'package example\n' + body
            metadata = {'file_sha256': hashlib.sha256(source.encode()).hexdigest(),
                        'roles': {'example.Amount': 'Prepared'}, 'types': {}}
            with self.subTest(body=body):
                self.assertEqual(self.invoke(source, metadata).returncode, 3)

    def test_domain_service_repository_is_allowed(self):
        import hashlib
        source = 'package example\nimport org.springframework.stereotype.Service\n@Service class CompanyDomainService(val repository: CompanyRepository) { fun register() = repository.save() }'
        metadata = {'file_sha256': hashlib.sha256(source.encode()).hexdigest(),
                    'roles': {'example.CompanyDomainService': 'DomainService'},
                    'types': {'example.CompanyRepository': 'repository'}}
        self.assertEqual(self.invoke(source, metadata).returncode, 0)

    def test_unsupported_typealias_and_backtick_import_hold(self):
        for source in ('typealias Storage = CompanyRepository',
                       'import jakarta.persistence.criteria.`CriteriaBuilder`',
                       'import jakarta.persistence.criteria.클래스'):
            with self.subTest(source=source):
                self.assertEqual(self.invoke(source).returncode, 3)


if __name__ == '__main__':
    unittest.main()
