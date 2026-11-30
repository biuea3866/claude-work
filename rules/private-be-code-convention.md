---
id: private-be-code-convention
title: [개인] BE 코드 컨벤션 (Kotlin / Spring Boot)
scope: task
level: MUST
context: private
paths:
  - "**/*.kt"
  - "**/*.kts"
---

# [개인] BE 코드 컨벤션 (Kotlin / Spring Boot)

개인 프로젝트용 BE 컨벤션 — Hexagonal Architecture + Rich Domain Model. `private-be-implementer`, `private-senior-be`, `private-code-reviewer`가 공통 참조한다 (SSOT). 회사 `be-code-convention.md`의 자급자족 복사본으로, 회사 rules 변경에 영향받지 않는다.

## 금지 패턴 (위반 시 즉시 중단 — private-code-reviewer p1)

개인 프로젝트에는 `harness-rules.json`이 없다. 이 표가 금지 패턴의 단일 기준이다.

| ID | 패턴 | 대체 |
|----|------|------|
| no-jpa-query | `@Query(` | QueryDSL CustomImpl (비관적 락은 `@Lock + @Query` 허용) |
| no-lob | `@Lob` | `@Type(JsonStringType::class)` + data class (라이브러리 없으면 의존성 추가) |
| no-stringified-json | snapshot/payload를 `String`·`Map<String,Any>`로 보유 | 의미 있는 data class로 타입화 |
| no-consumer-record | `ConsumerRecord<String, String>` | DTO 직접 매핑 + JsonDeserializer |
| no-local-datetime | `LocalDateTime` / `Instant` / `Clock` 타입 사용 | `ZonedDateTime`으로 통일 |
| no-clock-injection | 컴포넌트 빈에 `Clock` 주입 | Entity 캡슐화 메서드 내부에서 `ZonedDateTime.now()` 해결 |
| no-time-parameter | 도메인 캡슐화 메서드에 시간 인자 전달 (`returnItem(now)`) | 메서드 내부에서 시간 해결 (`returnItem()`) |
| no-default-constructor-values | Entity 생성자 `= ""` / `= 0` / `= ZonedDateTime.now()` | 호출부에서 명시적으로 전달 |
| no-double-bang | `!!` | `requireNotNull()` / `?:` / `?.let` |
| no-optional-return | `Optional<T>` 반환·보유 (`java.util.Optional`) | Kotlin nullable 타입 (`T?`) + `?:` / `?.let` |
| no-field-injection | 필드 주입 — `@Autowired` 필드, `lateinit var` + `@Value` | 생성자 주입. 같은 prefix 설정값이 2개 이상이면 `@ConfigurationProperties` data class로 묶어 주입 |
| no-repository-in-consumer | Consumer 내 `Repository.save/find` | UseCase 경유 |
| no-transactional-in-repository | `@Transactional` in `*Repository*.kt` | UseCase에서만 선언 |
| no-infra-in-domain | `import *.infrastructure.*` in `domain/**` | Domain interface 사용 |
| no-infra-in-application | `import *.infrastructure.*` in `application/**` | Domain interface 사용 |
| no-crosscontext-raw-read | 도메인 패키지 교차 참조 금지를 피하려고 **다른 컨텍스트 소유 테이블을 로우 쿼리(JdbcTemplate·네이티브 SQL)로 직접 읽는** read model — matching이 posting 소유 `job_postings`를 SQL로 조회하는 식. import만 없앴을 뿐 스키마 결합은 그대로라 규칙을 우회한 것 | 크로스 컨텍스트 조회·조합은 **application 레이어**에서 — UseCase가 소유 컨텍스트 DomainService를 호출해 도메인 객체로 받고, application 매퍼가 소비 컨텍스트의 입력 값 객체로 변환 ([크로스 컨텍스트 조합](#크로스-컨텍스트-조합-application-레이어-책임)) |
| no-external-state-check | `entity.status == X` (호출부 상태 비교) | Entity 행위 메서드(`entity.rent()`) / 질의 메서드(`entity.isRentable()`) |
| no-getter-chain-behavior | 래퍼/집계 객체의 내부를 꺼내 행위·검증 (`wrapper.inner.doX(..)`, `wrapper.inner.value` 비교) | 래퍼 자신의 캡슐화 메서드에 위임 (`wrapper.doX(..)`) |
| no-expose-value-for-external-logic | 객체 내부 값을 꺼내 외부 함수·검증에 전달 (`validate(obj.a, obj.b)`) | 그 판단 로직을 객체의 캡슐화 메서드로 (`obj.validate(..)`) |
| no-junit | 신규 테스트에 `org.junit.*` / `@Test` / SpringRunner | Kotest (BehaviorSpec/DescribeSpec/FunSpec) |
| no-conditional-on-property | 기능 on/off 분기에 `@ConditionalOnProperty` / `@Profile` (빈 등록 자체를 토글) | 피처 플래그 값을 런타임에 조회해 분기 ([피처 플래그](#피처-플래그-기능-토글)) |
| no-cross-context-reverse-dep | 공용 컨텍스트(payment·notification 등)가 주문/업무 컨텍스트(booking·goods·…) DomainService/Repository 역참조 — `OrderConfirmationGateway`류 `when(orderType)` 동기 디스패치 허브 | 공용 컨텍스트가 이벤트 발행 → 각 주문 컨텍스트가 자기 EventWorker로 확정 ([private-be-architecture-rule](./private-be-architecture-rule.md) "공용 컨텍스트 역참조 금지") |
| no-technical-item-name | 사용자 노출 문자열(PG 주문명 `itemName` 등)에 `"TYPE #id"`(`BOOKING #42`·`"$orderType #$orderId"`) 같은 기술 식별자 | 도메인의 사람이 읽는 이름(모집 제목·상품명·이벤트명 등). 이름은 그 주문 컨텍스트가 **자기 데이터로** 구성 (itemName 때문에 다른 컨텍스트 역참조 금지) |
| no-over-abstract-name | 도메인 의미가 없는 과도한 추상 네이밍 — 클래스·변수·메서드·테이블·컬럼에 `applications`·`event`·`suspend`·`data`·`info`·`item`·`type`·`status`·`process`·`handle` 같은 일반 명사 단독 사용 | 도메인 개념을 드러내는 이름 — `rentalApplications`/`membershipSuspension`/`RentalReturnedEvent`, 테이블 `rental_applications`, 컬럼 `suspended_reason`. "무엇의" 를 붙여 구체화 ([도메인 기반 네이밍](#도메인-기반-네이밍-과도한-추상화-금지)) |
| no-bean-config-wiring | 도메인·애플리케이션 서비스(DomainService·UseCase)를 별도 `@Configuration` + `@Bean` 클래스(`~DomainServiceConfig.kt`·`~UseCaseConfig.kt`)로 수동 배선 | Spring 컴포넌트 스캔 — 클래스에 `@Service`(DomainService·UseCase)·`@Component`(그 외 빈) 직접 부착. 배선 전용 Config 클래스는 만들지 않는다 ([DI: 컴포넌트 스캔](#di--컴포넌트-스캔-configbean-배선-금지)) |
| no-business-flow-in-infra | infrastructure 어댑터(`~RepositoryImpl`·`~GatewayImpl`)에 **비즈니스 흐름·다단계 쓰기 오케스트레이션·트랜잭션/원자성 관리**를 작성 — 예: 애그리게이트 자식 컬렉션을 수동 `delete-all + save-all` 시퀀스로 재작성하고 "원자성은 호출부 트랜잭션이 보장"을 주석/계약으로 떠넘김, 저장 중 조건 분기·계산으로 무엇을 쓸지 결정 | 애그리게이트는 **한 단위로 영속화** — JPA `@OneToMany(cascade, orphanRemoval)`로 매핑해 `repository.save(aggregate)` 한 번에 자식까지 반영. Infra는 **도메인↔영속 엔티티 매핑 + 단일 위임**만. 흐름·트랜잭션 경계·순서·조건은 application UseCase(`@Transactional`)·domain(DomainService/Entity)이 소유 ([Infra는 얇은 어댑터](#infrastructure는-얇은-어댑터-비즈니스-흐름-금지)) |
| no-jpa-criteria | JPA Criteria API 사용 | [정본 경계](#criteria-api와-값-객체의-경계) |
| pure-value-no-io | 값 객체의 I/O | [정본 경계](#criteria-api와-값-객체의-경계) |

### Criteria API와 값 객체의 경계

- **no-jpa-criteria**: `jakarta.persistence.criteria`·`javax.persistence.criteria`의 import(별칭·와일드카드 포함)와 완전 수식 참조를 금지한다. 조회는 JPA Repository 또는 QueryDSL CustomImpl을 사용한다. QueryDSL Predicate는 허용한다. 이 금지는 일반 import·alias 허용보다 우선한다.
- **pure-value-no-io**: VO·Request·Prepared 값은 입력 검증·계산·변환만 수행한다. Repository/Gateway 의존 주입·보유·호출, DB·네트워크·파일 I/O를 금지한다. 콜백·확장 함수로 숨긴 I/O도 동일하다. 순수 계산 메서드의 save 이름 자체는 금지하지 않는다.
- 조회·저장은 `@Service` DomainService가 도메인 Repository/Gateway 인터페이스로 수행한다. 기존 UseCase 트랜잭션 경계는 유지한다.

```kotlin
// infrastructure CustomImpl: QueryDSL 허용
fun findActive() = queryFactory.selectFrom(company).where(company.active.isTrue).fetch()
// VO: 전달된 값만 계산
 data class PreparedAmount(val quantity: Long, val unitPrice: BigDecimal) {
    fun total() = unitPrice.multiply(BigDecimal.valueOf(quantity))
}
@Service
class CompanyDomainService(private val repository: CompanyRepository) {
    fun register(company: Company) = repository.save(company)
}
```



## 레이어 책임

| 레이어 | 책임 | 허용 의존 | 금지 |
|---|---|---|---|
| **presentation** | 라우팅(Controller), 인증, Request→Command 변환, UseCase 호출, **Kafka Consumer/EventListener** (외부 이벤트 진입점), **UseCase 스케줄 트리거·비동기 진입점** (`~Scheduler.kt`) | application | 비즈니스 로직 |
| **application** | UseCase 단위 오케스트레이션 | domain | Repository/Gateway/DomainEventPublisher 직접 참조, 비즈니스 로직 |
| **domain** | 순수 비즈니스 로직 (Rich Domain Model), Repository·Gateway·DomainEventPublisher **interface 정의** | (없음, 단 Spring stereotype 애노테이션은 예외) | Infrastructure 참조, 다른 도메인 패키지 import |
| **infrastructure** | Domain interface 구현체 (Repository/Gateway/DomainEventPublisher), 기술 어댑터 (DB·Kafka·외부 API) | domain | — |

> **OutputPort 패턴은 사용하지 않는다.** Domain layer에 Repository / Gateway / DomainEventPublisher interface를 직접 정의하고, infrastructure가 구현한다.

> **DI는 컴포넌트 스캔으로 한다 (no-bean-config-wiring).** DomainService·UseCase에 `@Service`를 직접 부착해 Spring이 스캔·주입하게 하고, 배선 전용 `@Configuration`+`@Bean` 클래스는 만들지 않는다. 이 결정으로 **domain의 "아무것도 import하지 않는다(순수)" 규칙은 Spring stereotype 애노테이션(`@Service`/`@Component`) 한 가지만 예외로 완화**한다 — 그 외 프레임워크(JPA·Spring Data·Web·Kafka·infrastructure) import는 domain에서 여전히 금지다. Entity·Value Object·Repository/Gateway interface에는 애노테이션을 붙이지 않는다(빈이 아니다). 상세는 [DI: 컴포넌트 스캔](#di--컴포넌트-스캔-configbean-배선-금지).

### 레이어 의존 방향

```
presentation → application → domain ← infrastructure
```

- Domain은 어느 것도 import하지 않는다 (순수) — **예외: Spring stereotype 애노테이션(`@Service`/`@Component`)만 허용** (아래 "DI: 컴포넌트 스캔")
- 도메인 패키지 간 참조 금지 (`domain.rental`에서 `domain.product` import 불가, `domain.common`만 허용)

### DI: 컴포넌트 스캔 (`@Configuration`/`@Bean` 배선 금지)

- **도메인 서비스 Spring DI 허용**: DomainService는 `@Service`와 생성자 주입을 사용한다. 도메인 순수성을 이유로 Spring 등록을 금지하거나, 서비스 생성만 하는 `@Configuration`/`@Bean` 예외를 새로 만들지 않는다. 실제 설정·서드파티 빈 구성과 서비스 수동 배선을 구분한다.

빈 배선은 **Spring 컴포넌트 스캔**으로 한다. DomainService·UseCase에 애노테이션을 직접 붙여 스캔·주입되게 하고, **배선 전용 `@Configuration`+`@Bean` 클래스(`~DomainServiceConfig.kt`·`~UseCaseConfig.kt` 등)는 만들지 않는다** (no-bean-config-wiring). 서비스마다 Config 파일을 만드는 보일러플레이트를 없애는 것이 목적이다.

| 대상 | 애노테이션 | 근거 |
|---|---|---|
| DomainService | `@Service` | 도메인 서비스 빈 |
| UseCase | `@Service` | 애플리케이션 서비스 빈 |
| GatewayImpl·RepositoryImpl·DomainEventPublisher 구현·기타 어댑터 (infrastructure) | `@Component`(또는 `@Repository`) | 기술 어댑터 빈 |
| Entity·Value Object·Command/Request/Response DTO | (없음) | 빈이 아니다 — 매번 생성되는 값 |
| Repository·Gateway·DomainEventPublisher **interface** | (없음) | 구현체가 빈, interface는 아님 |

- **domain 순수성 완화의 범위**: 이 결정으로 domain은 `org.springframework.stereotype.Service`(및 `@Component`) **한 종류만** import를 허용한다. JPA(`@Entity`·`@Table`)·Spring Data·Web·Kafka·`org.springframework.context.annotation.*`(`@Configuration`/`@Bean`)·infrastructure 타입 import는 domain에서 **여전히 금지**다. 생성자 주입은 그대로 유지한다 (`@Autowired` 필드 주입 금지).
- **`@Configuration`이 여전히 필요한 경우**: 프레임워크/서드파티 빈(우리가 애노테이트할 수 없는 클래스 — `ObjectMapper`·`RestClient`·`KafkaTemplate` 커스터마이징·`WebClient` 등), 조건부/프로퍼티 바인딩 설정은 `@Configuration`을 쓴다. 금지 대상은 **우리 소유 서비스(DomainService·UseCase)를 `@Bean`으로 수동 배선하는 Config**다.
- **같은 prefix의 설정값이 2개 이상이면 `@ConfigurationProperties` data class로 묶는다** — 생성자 파라미터 `@Value`는 값 1개짜리 단순 주입에 한해 infrastructure에서만 허용한다 (domain·application 주입 금지는 "피처 플래그" 절 그대로). 기간은 `Duration`, 필수 값은 non-null + `@Validated`로 기동 시점에 실패시킨다. 설정 data class는 infrastructure에 두고, domain·application에는 Gateway나 값 객체로 노출한다 (domain은 `@Service`/`@Component` 외 Spring import 금지). 이미 `@Value`로 읽는 prefix에 값을 추가할 때는 그 prefix를 `@ConfigurationProperties`로 전환한다. 설정 data class의 기본값은 선택 설정에만 쓴다 (Entity 생성자 기본값 금지인 no-default-constructor-values와 별개).
- **DI 애노테이션으로 기능 토글 금지**: `@ConditionalOnProperty`/`@Profile`은 여전히 금지(no-conditional-on-property) — 컴포넌트 스캔은 무조건 등록이고, on/off는 런타임 플래그로 분기한다.

### infrastructure는 얇은 어댑터 — 비즈니스 흐름 금지

infrastructure 어댑터(`~RepositoryImpl`·`~GatewayImpl`)의 책임은 **도메인 객체 ↔ 영속/외부 엔티티 매핑 + 단일 위임**뿐이다. 무엇을 어떤 순서로 쓸지·언제 자식을 지우고 다시 넣을지·트랜잭션을 어떻게 원자적으로 묶을지 같은 **흐름 제어(오케스트레이션)는 비즈니스 로직**이며 application(UseCase)·domain(DomainService/Entity)이 소유한다 (no-business-flow-in-infra).

- **애그리게이트는 한 단위로 영속화한다.** 루트와 자식 컬렉션을 JPA `@OneToMany(cascade = [CascadeType.ALL], orphanRemoval = true)`(+ 자식 `@ManyToOne`)로 매핑하면, `repository.save(root)` 한 번이 자식 삽입·수정·삭제를 한 트랜잭션·한 단위로 반영한다. RepositoryImpl은 도메인 애그리게이트 → JPA 루트 엔티티로 변환해 `jpaRepository.save()` 한 번만 호출한다.
- **금지 신호**: RepositoryImpl `save()` 안의 ① 부모 저장 후 자식 `findAll → deleteAll → saveAll` 수동 재작성 시퀀스, ② "원자성은 호출부 트랜잭션이 보장한다"는 주석/계약(원자성은 매핑 구조와 UseCase `@Transactional`이 보장해야지 infra 주석이 요구할 일이 아니다), ③ 저장 도중 `if/when`으로 무엇을 쓸지 결정하는 분기·계산.
- **트랜잭션 경계는 UseCase `@Transactional`** 하나로 잡는다. infra가 자체적으로 여러 쓰기를 묶으려 하지 않는다.
- 조회(read) 쪽도 동일 — 여러 자식 테이블을 조합해 애그리게이트를 복원하는 매핑은 infra의 정당한 일이지만, "무엇을 조회할지"의 정책(필터·판정)은 domain/application이 정한 조건을 받아 수행할 뿐 infra가 비즈니스 규칙을 새로 만들지 않는다.

```kotlin
// ❌ BAD — RepositoryImpl.save()가 자식 컬렉션을 수동 재작성 + 원자성을 주석으로 떠넘김 (no-business-flow-in-infra)
override fun save(result: JobPostingMatchResult): JobPostingMatchResult {
    val saved = matchResultJpaRepository.save(rootEntity(result))
    // "원자성 계약: 호출부 트랜잭션 안에서 실행돼야 아래 삭제·삽입이 한 단위로 묶인다" ← infra가 요구할 일이 아니다
    matchedGroupJpaRepository.deleteAll(matchedGroupJpaRepository.findAllByMatchResultId(saved.id!!)) // 다단계 오케스트레이션
    matchedGroupJpaRepository.saveAll(result.matchedGroupIds().map { childEntity(saved.id, it) })
    workArrangementJpaRepository.deleteAll(workArrangementJpaRepository.findAllByJobPostingId(result.jobPostingId))
    workArrangementJpaRepository.saveAll(result.workArrangementEvidences().map { childEntity(result.jobPostingId, it) })
    return requireNotNull(findBy(result.jobPostingId))
}

// ✅ GOOD — 애그리게이트를 JPA cascade로 한 단위 저장. 자식 동기화는 orphanRemoval이 담당
@Entity
class JobPostingMatchResultJpaEntity(
    @Id @GeneratedValue val id: Long?,
    val jobPostingId: Long,
    // ...
    @OneToMany(mappedBy = "matchResult", cascade = [CascadeType.ALL], orphanRemoval = true)
    val matchedGroups: MutableList<JobPostingMatchedKeywordGroupJpaEntity>,
    @OneToMany(mappedBy = "matchResult", cascade = [CascadeType.ALL], orphanRemoval = true)
    val workArrangements: MutableList<JobPostingWorkArrangementJpaEntity>,
)

override fun save(result: JobPostingMatchResult): JobPostingMatchResult =
    matchResultJpaRepository.save(JobPostingMatchResultJpaEntity.from(result)).toDomain()
// 트랜잭션은 UseCase @Transactional 하나. 자식 delete/insert는 orphanRemoval이 한 단위로 처리.
```

### 크로스 컨텍스트 조합 (application 레이어 책임)

한 도메인이 다른 도메인의 데이터를 필요로 할 때, **두 컨텍스트를 아는 유일한 레이어는 application**이다. 소비 도메인이 직접 남의 데이터를 가져오지 않는다.

- **금지 (no-crosscontext-raw-read)**: 교차 참조 금지를 피하려고 소비 도메인의 infrastructure에서 다른 컨텍스트 소유 테이블을 **로우 쿼리(JdbcTemplate·네이티브 SQL)로 직접 읽는** read model. `import`만 사라질 뿐 **스키마 결합은 그대로**라 규칙의 목적(컨텍스트 격리)을 어긴다. 오히려 컴파일 가드가 없어져 스키마 드리프트가 런타임에만 터진다.
- **올바른 흐름**: application UseCase가 ① **소유 컨텍스트의 DomainService**를 호출해 그 도메인 객체(또는 Response)로 받고 → ② **application 레이어의 매퍼**가 소비 컨텍스트의 입력 값 객체(도메인 값 객체/Command)로 변환 → ③ **소비 컨텍스트 DomainService**에 그 값 객체를 넘긴다. 소유 컨텍스트는 자기 테이블만 자기 Repository(JPA/QueryDSL)로 읽는다.
- **소비 도메인 서비스 시그니처에 소유 도메인 타입을 두지 않는다** — 두면 domain→domain 참조다. 소비 도메인은 자기 값 객체(`EvaluationTarget` 등)만 입력받아야 순수하다. 변환은 두 도메인을 모두 의존해도 되는 application에서만 한다.

```kotlin
// ❌ BAD — matching infra가 posting 테이블을 로우 쿼리로 직접 조회 (no-crosscontext-raw-read)
class EvaluationTargetRepositoryImpl(private val jdbcTemplate: JdbcTemplate) : EvaluationTargetRepository {
    override fun findAllPending() = jdbcTemplate.query(
        "SELECT jp.id, jp.title, d.body FROM job_postings jp JOIN job_posting_descriptions d ...", // posting 소유 스키마에 결합
    ) { rs, _ -> EvaluationTarget(...) }
}

// ✅ GOOD — application이 posting DomainService로 받아 매핑, matching은 자기 값 객체만 입력
class MatchPostingsUseCase(
    private val postingDomainService: PostingDomainService,   // 소유 컨텍스트
    private val matchingDomainService: MatchingDomainService, // 소비 컨텍스트
) {
    @Transactional
    fun execute(command: MatchPostingsCommand): MatchPostingsResult {
        val postings = postingDomainService.getPendingWithBodyAndTags(command.scope) // posting 도메인 객체
        val targets = postings.map(EvaluationTargetMapper::from)                     // application 매퍼가 변환
        return MatchPostingsResult.of(matchingDomainService.evaluate(command.keywordSetId, targets))
    }
}
```

## UseCase 규칙 (핵심)

1. UseCase 1개 = 행위 1개 = 클래스 1개
2. `execute()` 10줄 이내
3. `@Transactional`은 UseCase에 선언 — 예외: 재시도·백오프가 있는 외부 호출을 하는 UseCase는 `@Transactional`을 붙이지 않는다. 호출 결과를 저장해야 하면 저장은 `@Transactional` UseCase로 분리하고, presentation 진입점이 외부 호출 UseCase → 저장 UseCase 순으로 호출한다
4. **DomainService만 호출** — Repository/Gateway/EventPublisher 직접 참조 절대 금지
5. 비즈니스 로직(검증/상태전이/계산) 금지 — Entity/DomainService 위임. UseCase 내부 `if + throw` 비즈니스 검증 금지

```kotlin
// ❌ BAD — UseCase가 Repository 직접 호출 + if+throw 나열
class RequestRentalUseCase(
    private val productRepository: ProductRepository,      // 금지 no-repo-in-usecase
    private val rentalRepository: RentalRepository,
) {
    @Transactional
    fun execute(command: RequestRentalCommand): RequestRentalResult {
        val product = productRepository.findById(command.productId)
            ?: throw ResourceNotFoundException(...)
        if (product.isOwnedBy(command.renterId)) {          // 금지 no-if-throw-in-usecase
            throw BusinessException(...)
        }
        val rental = Rental.create(...)
        return RequestRentalResult.of(rentalRepository.save(rental))
    }
}

// ✅ GOOD — UseCase는 DomainService만 호출
class RequestRentalUseCase(
    private val rentalDomainService: RentalDomainService,
) {
    @Transactional
    fun execute(command: RequestRentalCommand): RequestRentalResult {
        val rental = rentalDomainService.requestRental(command)
        return RequestRentalResult.of(rental)
    }
}

// DomainService에서 조회 + 검증 + 실행
class RentalDomainService(
    private val rentalRepository: RentalRepository,
    private val productDomainService: ProductDomainService,
    private val eventPublisher: DomainEventPublisher,
) {
    fun requestRental(command: RequestRentalCommand): Rental {
        val product = productDomainService.getProductById(command.productId)
        product.validateNotOwnedBy(command.renterId)   // Entity 내부에서 throw
        product.validateAvailableForRental()
        val rental = Rental.create(command)
        return rentalRepository.save(rental).also {
            eventPublisher.publishAll(it.pullDomainEvents())
        }
    }
}
```

## 파일 구성과 이름

- 독립적인 책임을 갖는 클래스는 기본적으로 클래스별 파일로 분리하고 파일명을 클래스명과 맞춘다. 서비스·DTO·값 객체·저장소 구현·테스트 대역에도 적용한다. 한 파일에 여러 독립 클래스를 편의상 모으지 않는다.
- 특정 클래스 내부에서만 의미를 갖는 작은 private 중첩 타입처럼 함께 둘 이유가 명확한 경우는 예외로 둘 수 있다. 예외의 결합 이유를 설계 또는 변경 근거에 남긴다. Entity의 클래스별 파일 분리 의무는 이 예외로 완화하지 않는다.
- 최상위 함수만 있는 파일도 역할별로 분리하고 도메인 개념과 수행하는 일을 드러내는 이름을 쓴다. 예: `IdentityAliasNormalization.kt`, `SourcePublicationTestFixtures.kt`. `Utils.kt`·`Common.kt`·`Functions.kt`처럼 역할을 알 수 없는 이름에 무관한 함수를 모으지 않는다.
- 함수 파일 분리는 도메인 캡슐화를 대신하지 않는다. 객체가 소유해야 하는 검증·상태 판단은 해당 객체의 메서드로 유지한다. 파일별 import·공백·분리한 helper를 포함한 전체 소유 production 줄 수를 다시 산정한다.
- 진행 중인 티켓의 파일 소유 범위를 넘는 분리는 경로·참조·줄 수·의존성과 검증 범위를 갱신한 뒤 진행한다. 기존 회귀와 원본 리뷰 판정을 보존하며 파일 분리 때문에 정식 리뷰를 다시 수행하지 않는다.

- **예외 발생 보조 함수의 소유권**: 특정 예외를 발생시키는 공용 조건 검사 함수는 무관한 최상위 helper로 두지 않고 해당 예외 클래스의 companion object 또는 정적 팩터리에 캡슐화한다. 예를 들어 `unavailableUnless(condition)`가 `SourceReferenceUnavailable`만 던진다면 `SourceReferenceUnavailable` 내부에서 제공한다. 업무 조건의 계산·상태 판단은 원래 도메인 객체가 소유하고 예외 클래스에는 Boolean 조건 확인과 예외 생성만 둔다. 기존 예외 타입·발생 시점·조건 의미를 보존한다.

## Entity 규칙 (Rich Domain Model)

- **Entity는 클래스마다 별도 파일**: 한 Kotlin 파일에 여러 Entity 클래스를 선언하지 않는다 (`one-entity-per-file`). JPA Entity와 도메인 Entity 모두 클래스명과 같은 파일로 분리하며, 공통 mapped superclass도 독립 파일에 둔다. 분리된 각 파일의 import·선언·생성자·getter·공백은 티켓 전체 물리줄 산정에 포함한다.
- **Entity 내부 상태 판단·선택 캡슐화**: 개정 번호 비교, 상태 전이 가능 여부, 용도별 권리 선택은 그 상태를 소유한 Entity 메서드에 둔다. 호출부의 `first.currentRevisionNo != 1L` 및 `usageState(policy, usage)`에서 여러 권리 getter를 읽어 분기하는 구현은 금지한다. 호출부는 `isInitialRevision()`·`rightFor(usage)`처럼 의도가 드러나는 행위를 호출한다. 원시 매핑·표시용 getter와 업무 판단을 구분하며, 외부 확장함수나 helper로 옮겨 캡슐화를 대신하지 않는다.
- **복합 권리·인가 검증 캡슐화**: 정책의 owner/environment 일치, 전체·STORAGE·요청 용도 권리, 유일한 권리 항목과 확인 시각의 cutoff 가시성은 정책 Entity와 권리 Entity가 소유한다. Repository가 getter를 연결해 이 규칙을 재구현하지 않는다. `Authorization`도 `requireScope(requiredScope)`처럼 자기 권한 검증을 제공하며 호출부의 `require(AccessScope.READ in authorization.scopes)`를 대신한다. 별도 도메인 타입을 Entity에 주입하지 않고 자기 값 또는 스칼라 인자로 받고, UNKNOWN·중복·누락·미래 시각의 기존 거부 의미를 유지한다. SQL 조회 조건·단순 DTO 매핑은 업무 판단과 구분한다.
- **발행 검증·재시도 판단 캡슐화**: 연구·정책 발행의 개정 순서/기대 버전/CAS 선행 판단, 같은 개정 재시도와 내용 일치 비교는 해당 상태를 소유한 도메인 객체·값 객체의 행위로 둔다. 후보 ID·출처 pin·시각 정밀도는 해당 후보/발행 객체가 검증하고 집합 중복·소유 범위·참조 집합 정합성은 발행 집계가 검증한다. DomainService의 외부 `matches(request, winner)`·getter 체인·분산 require로 재구현하지 않는다. 요청 객체는 소유 검증을 위임·조합할 수 있으나 서비스는 조회·조율·저장 흐름을 담당한다. 캡슐화 변경으로 ID 배정/쓰기 전 거부, 전체 내용 비교, 동일 재시도, CAS 충돌, 원자성·롤백의 기존 의미를 약화하지 않는다.



- 비즈니스 로직(검증/상태 전이/계산)은 Entity 메서드에 캡슐화
- Entity 내부에 `Repository / Gateway / DomainEventPublisher` 주입 금지 — Entity는 순수
- Anemic Domain Model(getter/setter만) 금지
- 상태 전이는 Enum 내부 `canTransitTo()`로 캡슐화
- Domain Event는 Entity 내부 `@Transient domainEvents` 리스트에 적재 → DomainService가 `DomainEventPublisher.publishAll()`로 발행
- 다른 도메인 데이터는 **ID(Long)만 보유** — Entity 객체 직접 참조 금지

### 캡슐화 위임 (Tell, Don't Ask / 디미터 법칙)

객체(Entity·래퍼·집계 DTO)의 **내부를 꺼내 호출부에서 처리하지 않는다.** 내부 구성요소에 대한 행위·검증은 그 객체가 **자기 메서드로 노출**해 위임받게 한다.

- **기차 충돌 금지**: `wrapper.inner.doSomething()`처럼 getter로 하위 객체를 꺼내 그 메서드를 호출하지 않는다. 래퍼가 `wrapper.doSomething()`을 노출한다.
- **내부 값 추출 후 외부 검증 금지**: `validate(obj.a, obj.b)`처럼 내부 값을 꺼내 외부 함수에 넘기지 않는다. 판단 로직을 `obj.validate(..)`로 객체 안에 둔다.
- 여러 구성요소를 묶은 집계 타입(`XxxWithYyy` 등)은 구성요소의 행위를 **자기 메서드로 재노출**한다 — 호출부는 구성요소 존재를 몰라야 한다.
- 이 규칙은 [no-getter-chain-behavior]·[no-expose-value-for-external-logic]로 강제되며, [no-external-state-check](호출부 상태 비교 금지)와 같은 원칙의 확장이다.

```kotlin
// ❌ BAD — 내부를 꺼내 호출부에서 처리 (기차 충돌 + 값 추출 후 외부 검증)
productWithStock.product.requireOwnedBy(ownerUserId)
validateQuantityWithinStock(productId, limitedQuantity, productWithStock.stockQuantity)

// ✅ GOOD — 래퍼가 캡슐화 메서드로 위임받는다
productWithStock.requireOwnedBy(ownerUserId)
productWithStock.validateQuantityWithin(limitedQuantity)

// ProductWithStock 내부
class ProductWithStock(private val product: Product, private val stockQuantity: Int) {
    fun requireOwnedBy(userId: Long) = product.requireOwnedBy(userId)
    fun validateQuantityWithin(requested: Int) {
        if (requested > stockQuantity) throw QuantityExceedsStockException(requested, stockQuantity)
    }
}
```

### Domain Entity와 JPA Entity 분리 시 — POJO 생성·필드 규칙

1. **생성자 `private`** — 정적 팩토리 메서드로만 생성: `create(command)`(신규, 검증 포함) / `reconstitute(...)`(영속화 복원, 무검증)
2. **생성자 파라미터 기본값 금지** — `= null`, `= 0`, `= ""` 금지. 초기값은 팩토리 메서드 내부에서 명시적으로.
3. **필드 `private var`** — `public var`도 `val`도 아님. 상태 변경은 의도가 드러나는 비즈니스 메서드로만. 읽기 노출은 `get()`-only 프로퍼티.

```kotlin
// ✅ GOOD
class Rental private constructor(
    private var status: RentalStatus,
    private var returnedAt: ZonedDateTime?,
) {
    val currentStatus: RentalStatus get() = status
    val isReturned: Boolean get() = returnedAt != null

    companion object {
        fun create(command: RequestRentalCommand): Rental {
            require(command.productId > 0) { "productId must be positive" }
            return Rental(status = RentalStatus.REQUESTED, returnedAt = null)
        }
        fun reconstitute(status: RentalStatus, returnedAt: ZonedDateTime?): Rental =
            Rental(status = status, returnedAt = returnedAt)
    }

    // 시간은 인자로 받지 않고 캡슐화 메서드 내부에서 해결한다
    fun returnItem() {
        status.validateCanReturn()
        this.status = RentalStatus.RETURNED
        this.returnedAt = ZonedDateTime.now()
    }
}
```

## 시간 타입 규칙

- 시간 타입은 **`ZonedDateTime`으로 통일** — `LocalDateTime`·`Instant`·`Clock` 사용 금지.
- **컴포넌트 빈에 `Clock` 주입 금지** — "테스트를 위한 Clock DI" 패턴을 쓰지 않는다.
- **도메인 캡슐화 메서드에 시간 인자를 넘기지 않는다** — `returnItem(now: ZonedDateTime)` ✗. 시간이 필요한 상태 전이는 메서드 내부에서 `ZonedDateTime.now()`로 해결한다 — `returnItem()` ✓.
- 시간 검증이 필요한 테스트는 결과 필드의 범위 검증(전후 시각 사이인지)으로 처리한다.

## 외부 API 호출 구조

- 외부 API 호출도 Repository와 동일하게 **domain interface + infrastructure 구현** 구조를 따른다: domain에 `~Gateway.kt` interface 정의 → infrastructure에 `~GatewayImpl.kt` 구현.
- HTTP 클라이언트(`XXXClient` — RestClient·WebClient·Feign 등)는 **GatewayImpl에만 DI**한다. domain·application 레이어에 Client 타입이 노출되면 안 된다.
- Client의 요청/응답 DTO는 infrastructure에 두고, GatewayImpl이 도메인 타입으로 변환해 반환한다.
- **신규 포트가 메서드 하나뿐이면 `fun interface`로 선언**한다 — 테스트에서 람다로 대체할 수 있다. 기존 포트를 소급 변경하지 않고, MockK 사용은 그대로 허용한다.
- **인증 헤더는 프레임워크 API로 만든다** — Basic은 `headers { it.setBasicAuth(id, secret) }`, Bearer는 `setBearerAuth(token)`, API key는 `set(헤더명, 값)`. 공통이면 클라이언트 빈의 `defaultHeaders`. `Base64` 직접 인코딩을 호출마다 복사하지 않는다.
- **응답 검증 실패는 infrastructure 전용 예외로 올린다** — `check()`/`checkNotNull()`의 `IllegalStateException` 하나로 뭉치지 않는다. 원인(응답 없음·필수 필드 누락·불완전 목록)을 구분하고, 도메인으로 전달해야 하면 GatewayImpl 경계에서 도메인 예외로 변환한다.
- **페이지네이션 조회는 전 페이지 성공 시에만 결과를 반영**한다 — 한 페이지라도 실패하면 예외로 올려 호출부가 직전 성공 값을 유지하게 한다 ("백그라운드 작업·캐시" 절). 종료 조건(`totalCount` 도달)과 최대 페이지 수 가드를 함께 두고, 최대 페이지 수는 상수(매직 넘버 금지)로 선언한다.

```kotlin
// domain/payment/PaymentGateway.kt
interface PaymentGateway {
    fun charge(payment: Payment): PaymentResult
}

// infrastructure/payment/PaymentGatewayImpl.kt
@Component
class PaymentGatewayImpl(
    private val tossPaymentClient: TossPaymentClient,   // Client는 여기에만 DI
) : PaymentGateway {
    override fun charge(payment: Payment): PaymentResult =
        tossPaymentClient.requestPayment(payment.toClientRequest()).toDomain()
}
```

## 백그라운드 작업·캐시

- **어댑터 자체 갱신 주기 작업은 Spring이 관리한다** (UseCase 주기 실행은 presentation `~Scheduler` — "Spring 프레임워크 활용" 표) — infrastructure 어댑터의 `@Scheduled(fixedDelayString = "${설정키}")`(또는 주입받은 `TaskScheduler`)로 트리거만 걸고, 판단 로직은 두지 않는다. 주기 작업을 위해 `Executors.new...`·`Thread(...)`를 직접 만들어 수명주기(`InitializingBean`/`DisposableBean`)를 손수 관리하지 않는다. 주기 값은 `@ConfigurationProperties`의 같은 키를 쓰고, 설정 값은 `PT5M` 같은 ISO-8601 `Duration` 표기로 둔다.
- **기동 직후 한 번 채워야 하는 값**은 infrastructure 어댑터의 `@PostConstruct`에서 동기 로드한다 — 실패 시 정책(기동 중단 vs 기본값으로 시작)을 코드와 문서에 명시한다. domain 서비스는 외부 호출을 하지 않는다.
- **메모리 캐시는 불변 스냅샷 + `AtomicReference` 교체**로 구현한다 — 조회 경로는 스냅샷만 읽어 호출 스레드를 막지 않는다. 갱신은 완성된 새 스냅샷을 `set`하는 것으로만 한다(부분 갱신 금지). 시각 판정은 스냅샷이 캡슐화한다 (`isStale(maxStale)` 내부에서 `ZonedDateTime.now()` — `Clock` 주입·시간 인자 금지).
- **갱신 실패 시 정책을 명시**한다 — 마지막 성공 값을 유지하는 최대 시간(`maxStale`)과 초과 후 동작(기본값 폴백)을 설정으로 두고, 폴백 전환은 `warn` 로그에 더해 알림 가능한 지표로 남긴다.
- **역할 분리** — `maxStale` 판정·폴백 같은 정책은 스냅샷 객체(domain 또는 어댑터 내부 값 객체)가 갖고, 스케줄 트리거·외부 호출·`AtomicReference` 교체는 infrastructure 어댑터가 한다. domain 서비스는 스레드·스케줄러·외부 호출을 가지지 않는다.

## Spring 프레임워크 활용 (적극 활용)

- **프레임워크가 제공하는 기능은 직접 만들지 않는다.** 스레드풀·재시도 루프·캐시 맵·인증 헤더 인코딩·입력 검증·예외→응답 변환을 손으로 구현하기 전에 아래 표의 Spring 기능으로 되는지 먼저 확인한다. 직접 구현하면 "제공 기능으로 안 되는 이유"를 PR 본문 "추가 유의사항"에 1줄 남긴다. 필요한 의존성이 없으면 추가한다.
- **도메인 순수성은 그대로 유지한다** — 아래 기능은 표의 레이어에서만 쓴다. domain은 `@Service`/`@Component` 외 Spring import 금지 ("DI: 컴포넌트 스캔" 절).

| 목적 | Spring 기능 | 위치 | 대체되는 직접 구현 |
|---|---|---|---|
| 입력 형식 검증 | Bean Validation — Request에 `@field:NotBlank`·`@field:Positive` 등 + Controller `@Valid` | presentation | Controller 안 `if` 검증 나열 (비즈니스 검증은 Entity, 형식 검증만 여기) |
| 예외 → 응답 변환 | `@RestControllerAdvice` + `ProblemDetail` (레포에 기존 에러 응답 포맷이 있으면 그 포맷이 우선) | presentation | Controller별 try-catch |
| 설정 바인딩 | `@ConfigurationProperties` (+ `@Validated`) | infrastructure | `@Value` 산재 ("DI" 절) |
| UseCase 주기 실행 | `@Scheduled` + `@EnableScheduling` — UseCase를 호출하는 트리거 | presentation (의존 방향상 infrastructure는 application을 호출할 수 없다) | `Executors.new...`·`Thread` 직접 생성 |
| 어댑터 자체 갱신 | `@Scheduled` — 어댑터 내부 스냅샷 갱신 ("백그라운드 작업·캐시" 절) | infrastructure | 수제 `ScheduledExecutorService` |
| 비동기 실행 | `@Async("전용 TaskExecutor 빈 이름")` + `@EnableAsync` — 호출 스레드의 트랜잭션·`ThreadLocal`(보안 컨텍스트·MDC)은 전파되지 않는다 | presentation (진입점에서 UseCase 비동기 호출) | `Thread`·`CompletableFuture.runAsync` 기본 풀 |
| 재시도 | 레포 Spring 버전에 맞는 **한 가지로 고정** — Framework 7+: core `@Retryable` + `@EnableResilientMethods` / 6.x: spring-retry `@Retryable`·`@Recover` + `@EnableRetry` + AOP 의존성. 멱등한 호출에만 붙이고, 호출 UseCase는 `@Transactional`을 붙이지 않는다 (백오프 동안 DB 트랜잭션을 잡지 않게 — "UseCase 규칙" 3의 예외) | infrastructure (`GatewayImpl`) | `for`/`while` 재시도 루프 |
| 메서드 결과 캐시 | `@Cacheable`/`@CacheEvict` + `@EnableCaching` + **TTL·최대 크기를 설정한 CacheManager**(예: Caffeine — TTL 없는 기본 `ConcurrentMapCache` 금지). 캐시 값은 불변 타입(domain 값 객체 또는 infrastructure 내부 외부 API 응답 DTO)만, 가변 Entity·application Response 캐시 금지 | infrastructure (`RepositoryImpl`·`GatewayImpl`) | `ConcurrentHashMap` 수제 캐시. 주기 갱신 + "실패 시 마지막 값 유지" 정책이 필요하면 "백그라운드 작업·캐시"의 스냅샷, 그 외(정책 없는 목록 포함)는 `@Cacheable` |
| 외부 HTTP 호출 | `RestClient` + 선언형 `@HttpExchange` 인터페이스(`HttpServiceProxyFactory`), 타임아웃은 클라이언트 빈에 명시 | infrastructure (`GatewayImpl`에만 DI) | 호출마다 URL·헤더 문자열 조립. 블로킹 호출에 `WebClient.block()` 금지 (리액티브 흐름에서만 `WebClient`) |
| 인증 헤더 | 클라이언트 빈의 `defaultHeaders`·요청 인터셉터, 개별 호출은 `setBasicAuth`/`setBearerAuth` ("외부 API 호출 구조" 절) | infrastructure | `Base64` 직접 인코딩 |
| 단순 조회 | Spring Data 파생 쿼리 메서드(`findByStatusAndOwnerId`) — **단일 테이블·조건 3개 이하·join 없음·동적 조건 없음**일 때만 | infrastructure (`JpaRepository`) | 위 기준 안의 조회를 QueryDSL로 작성. 기준을 넘으면 QueryDSL CustomRepositoryImpl. `@Query`는 여전히 금지 (비관적 락 `@Lock + @Query` 예외 유지) |
| 읽기 전용 트랜잭션 | 조회 UseCase에 `@Transactional(readOnly = true)` | application | 읽기에 쓰기 트랜잭션 사용 |
| 지표·헬스 | Micrometer `MeterRegistry`·Actuator `HealthIndicator` | infrastructure | 로그로만 남기는 폴백 전환·장애 신호 (domain·application에 `MeterRegistry` 주입 금지) |

- **프록시 기반 기능은 자기 호출에 적용되지 않는다** — `@Transactional`·`@Cacheable`·`@Async`·`@Retryable`을 붙인 메서드를 같은 클래스 안에서 호출하면 동작하지 않는다. 별도 빈으로 분리해 주입받아 호출한다.
- **Kotlin 프록시 대상 클래스는 `open`이어야 한다** — `kotlin("plugin.spring")`(all-open)이 적용돼 있는지 확인하고, 클래스마다 `open`을 수동으로 붙이지 않는다.
- **Kotlin 애노테이션은 use-site target을 명시한다** — data class 프로퍼티의 검증은 `@field:NotBlank`처럼 붙인다 (생략하면 생성자 파라미터에만 붙어 동작하지 않는다). `@Validated` `@ConfigurationProperties` data class의 검증 애노테이션도 같다.
- **애노테이션은 책임 레이어 밖으로 새지 않는다** — `@Cacheable`·`@Async`·`@Retryable`·`@Scheduled`를 domain·UseCase에 붙이지 않는다. 기능 on/off를 `@ConditionalOnProperty`·`@Profile`로 분기하는 것은 계속 금지다 (no-conditional-on-property).
- **프록시 기반 기능은 Spring 컨텍스트 테스트로 검증한다** — 캐시 적중·재시도 횟수·트랜잭션 롤백은 MockK 단위 테스트로 확인할 수 없다. infrastructure·presentation 통합 테스트(Kotest + Spring 컨텍스트 + TestContainers)에서 검증한다.

## 코틀린 함수형 프로그래밍 (적극 활용)

- 컬렉션 변환은 루프 대신 함수형 체인 — `map`/`filter`/`groupBy`/`fold`/`associateBy`. 단 한 체인이 3단계를 넘어 읽기 어려우면 중간 변수로 분리한다.
- 불변 우선 — `val` + 불변 컬렉션(`List`, `Map`)이 기본. `var`·`MutableList`는 지역 스코프에 한정.
- 스코프 함수를 의도에 맞게 — 변환 `let`, 부수 효과 `also`, 수신 객체 구성 `apply`. 남용으로 중첩되면 오히려 분리.
- `sealed class`/`sealed interface` + `when` 전수 분기 — else 브랜치 없이 컴파일러가 누락을 잡게 한다.
- null 처리는 함수형으로 — `?.let`, `?:`, `takeIf` (`!!` 금지는 상단 표와 동일).
- 고차 함수·함수 타입으로 중복 제거 — 동일 구조의 try-catch·트랜잭션 래핑 등.

## 객체지향·디자인 패턴 (적극 활용)

- **분기 대신 다형성** — 타입·상태별 if-else/when 분기가 2곳 이상 반복되면 sealed class·enum 메서드·전략 패턴으로 치환한다.
- 상황에 맞는 패턴을 명시적으로 채택하고 이름을 드러낸다:
  - 생성 — 정적 팩토리 메서드(`create`/`reconstitute`), 필요 시 빌더 대신 named argument
  - 행위 — 전략(정책 교체), 템플릿 메서드(공통 흐름 + 훅), 상태(상태 전이가 복잡할 때)
  - 구조 — 데코레이터(횡단 기능), 컴포지트(트리 구조)
- 패턴은 문제가 있을 때 도입한다 — 예상 확장을 위한 선제 추상화(스펙 없는 인터페이스 다중 구현)는 금지. "지금 두 번째 구현이 존재하는가"를 기준으로 한다.

## 네이밍 컨벤션

### 도메인 기반 네이밍 (과도한 추상화 금지)

클래스·객체·변수·메서드·DB 테이블·컬럼·이벤트·토픽 이름은 **그 도메인 개념을 드러내야** 한다. `applications`·`event`·`suspend`·`data`·`info`·`item`·`type`·`status`·`manager`·`process`·`handle` 같은 **일반 명사 단독**은 무엇을 다루는지 가리므로 금지한다 (no-over-abstract-name).

- **"무엇의" 를 붙여 구체화한다** — `applications` ✗ → `rentalApplications`·`membershipApplications` ✓ / `suspend()` ✗ → `suspendMembership()`·`suspendRental()` ✓ / `event` ✗ → `RentalReturnedEvent` ✓.
- **한 컨텍스트 안에서 자명하면 도메인명은 생략 가능하다** — `rental` 패키지 안의 Entity는 `Rental`, 그 안의 상태 컬럼은 `status`로 충분하다. 문제는 **경계를 넘어 의미가 모호해지는 이름**(공용 테이블 `applications`, 전역 `EventEntity`, 범용 `DataService`)이다.
- **판단 기준**: 이름만 보고 "무슨 도메인의 무엇인지" 답할 수 있으면 통과. `suspend` → "무엇을 정지?" 가 남으면 실패 → `suspendMembership`.
- 상태·타입 enum 값은 영문 유지하되 enum **타입명**에 도메인을 담는다 — `Status` ✗ → `RentalStatus` ✓, `Type` ✗ → `PaymentMethodType` ✓.
- DB 테이블·컬럼도 동일 — 상세는 [private-db-schema-convention](./private-db-schema-convention.md) "명명"·[private-mongodb-convention](./private-mongodb-convention.md) "명명".

| 역할 | 위치 | 파일명 |
|---|---|---|
| Controller | presentation | `~ApiController.kt` |
| Kafka Consumer / EventListener | presentation | `~EventWorker.kt` |
| UseCase 스케줄 트리거·비동기 진입점 | presentation | `~Scheduler.kt` |
| UseCase | application | `~UseCase.kt` |
| Entity | domain | 도메인명 (`Rental.kt`) |
| Domain Repository (DB 영속화) | domain | `~Repository.kt` (interface) |
| Domain Gateway (외부 시스템 호출) | domain | `~Gateway.kt` (interface) |
| Domain Event Publisher | domain | `DomainEventPublisher.kt` (interface) |
| JPA Repository | infrastructure | `~JpaRepository.kt` |
| Repository 구현 | infrastructure | `~RepositoryImpl.kt` |
| Gateway 구현 | infrastructure | `~GatewayImpl.kt` |
| Event Publisher 구현 | infrastructure | `KafkaDomainEventPublisher.kt` 등 |
| Command | application | `~Command.kt` |
| Request | presentation | `~Request.kt` |
| Response | application | `~Response.kt` |

- **Repository vs Gateway**: Repository → DB 영속화 / Gateway → 외부 시스템 호출 (외부 API·SMS·이메일·결제·푸시)
- PK는 `id`로 통일, 참조 컬럼은 `user_id`, `product_id`
- 변수명 풀네임 강제 — `workspaceId` ✓, `ws` ✗. 약어 금지: `comp` → `component`

### 메서드 네이밍 — 동사 (+ 필요 시 전치사)

전치사는 의미를 더할 때만 붙이고, **전치사 뒤의 키·범위 이름은 생략**해 시그니처가 표현하게 한다.

| 전치사 | 의미 | 예 |
|---|---|---|
| `~By` | 조회·식별 키 | `findBy(userId)`, `deleteBy(scopeId)` |
| `~To` / `~From` | 변환 대상 / 출처로부터 생성 (짝) | `toResponse()` / `fromEntity(entity)` |
| `~With` | 동반 인자 | `mergeWith(other)` |
| `~In` | 범위·소속 | `findAllIn(scopeId)` |
| `~For` | 용도·대상 | `forMember(userId)` |

- 단순 동작은 전치사 없이 — `save(entity)`, `delete(id)`
- `findByScope(scopeType, scopeId)` → `findBy(scopeType, scopeId)`. 단 파라미터 타입만으로 구분이 안 되면 접미사 유지 — `forMember(userId: Long)` vs `forRole(roleId: Long)`
- **예외**: Spring Data JpaRepository 파생 쿼리는 프레임워크가 파싱하므로 `findByScopeTypeAndScopeId(...)` 유지. 중복 제거는 도메인 interface에만 적용
- 안티패턴: 의미 없는 전치사 부착(`saveBy`), 모호한 이름, `getXxx` 남용(조회 키가 있으면 `findBy~`)

### 팩토리 메서드 네이밍 (`of~` vs `for~` vs `from~`)

- `of~`: 인자 객체 자체로부터/집계로 생성 — `Result.of(entity)`
- `from~`: 단일 파라미터 타입 변환 — `fromEntity(entity)`
- `for~`: 특정 대상·용도를 위해 생성, 인자가 식별자일 때 — `forMember(userId)`. `ofMember(userId)`는 의미 불일치로 금지
- 그 외 표준 관례 (Effective Java Item 1): `valueOf` / `getInstance` / `newInstance`·`create` / `getType` / `newType`

## DTO 흐름

```
Request (presentation) → Command (application) → Entity (domain) → Response (application) → 그대로 presentation 반환
```

- Request: 외부 입력 형태 / Command: UseCase 실행 파라미터 (`toCommand()`로 변환) / Response: UseCase 반환값, presentation이 그대로 사용
- Controller가 Entity를 그대로 응답으로 반환 금지

## 트랜잭션 & 이벤트

| 상황 | 위치 |
|---|---|
| 기본 트랜잭션 | UseCase `@Transactional` |
| Domain Event 발행 | DomainService가 `DomainEventPublisher` interface(domain)로 호출, 구현체는 infrastructure |
| 이벤트 처리 (Layer 1) | `@TransactionalEventListener(AFTER_COMMIT)` — **presentation layer**, UseCase 경유 |
| 도메인 간 이벤트 (Layer 2) | Kafka 토픽 발행/구독 — 무관한 도메인, 비동기 |

> **이벤트를 언제 Spring ApplicationEvent(Layer 1)로, 언제 Kafka(Layer 2)로 나눌지** — 2단계 레이어 판단·발행/구독 구조는 [private-be-architecture-rule](./private-be-architecture-rule.md)이 SSOT다. 이 표는 코드 위치 규칙만 다룬다.

## 피처 플래그 (기능 토글)

기능의 on/off·점진 공개·A/B는 **피처 플래그 값을 런타임에 조회해 분기**한다. `@ConditionalOnProperty`·`@Profile`로 빈 등록 자체를 토글하지 않는다.

- **`@ConditionalOnProperty` / `@Profile` 금지 (no-conditional-on-property)** — 빈 존재 여부를 설정으로 가르면 ① 토글 변경에 재기동이 필요하고 ② 두 경로를 한 배포로 검증할 수 없으며 ③ 무중단 롤백(플래그 OFF)이 불가하다. 기능 분기는 코드 안에서 플래그를 조회해 처리한다.
- **레포에 피처 플래그 메커니즘이 이미 있으면 그것을 쓴다** — 새 토글 방식을 만들지 않는다. 기존 플래그 조회 지점을 찾아 동일한 방식으로 분기한다.
- **플래그 조회는 domain interface(Gateway) 뒤로 숨긴다** — DomainService가 `FeatureFlagGateway.isEnabled(flagKey)` 형태로 조회하고, 구현체(설정·외부 플래그 서비스·DB)는 infrastructure에 둔다. `@Value`·`Environment`를 domain/application에 직접 주입하지 않는다.
- **분기 결과는 Rich Domain으로** — 플래그 값을 꺼내 UseCase에서 `if + throw`로 나열하지 않는다. 플래그로 갈리는 정책은 Entity/DomainService의 캡슐화 메서드에 위임한다 (no-external-state-check와 동일 원칙).
- **양쪽 경로 모두 테스트** — 플래그 ON/OFF 두 케이스를 테스트로 강제한다. 플래그 조회를 Mock으로 주입해 분기별 동작을 검증한다.
- 플래그 제거 시점(기능 안정화 후 분기·플래그 삭제)을 설계 문서 Release Scenario에 함께 명시한다 — 영구 잔재 방지.

```kotlin
// ❌ BAD — @ConditionalOnProperty로 빈 자체를 토글 (재기동 필요, 무중단 롤백 불가)
@Component
@ConditionalOnProperty(name = ["rental.new-pricing.enabled"], havingValue = "true")
class NewPricingPolicy : PricingPolicy { ... }

// ✅ GOOD — 런타임 플래그 조회 + domain interface 뒤로 숨김
// domain/pricing/FeatureFlagGateway.kt
interface FeatureFlagGateway {
    fun isEnabled(flagKey: String): Boolean
}

// domain/pricing/PricingDomainService.kt
class PricingDomainService(
    private val featureFlagGateway: FeatureFlagGateway,
) {
    fun priceFor(rental: Rental): Money =
        rental.calculatePrice(useNewPricing = featureFlagGateway.isEnabled("rental.new-pricing"))
}
```

## 클린 코드 규칙

- UseCase `execute()` 10줄 이내 / DomainService 메서드 15줄 이내 / 단일 메서드 100줄 초과 금지
- 한 메서드는 하나의 추상화 수준만 (`entity.markPaid()`와 `repository.save()` 공존 금지)
- Guard clause(early return) 적극 사용, if-else 중첩 depth 2 이상 금지
- 매직 넘버/문자열 금지 (상수/enum), 주석 대신 메서드명으로 의도 표현
- **`catch (e: Exception)`으로 `InterruptedException`을 삼키지 않는다** — 인터럽트 상태를 복원하거나 재던진다: `catch (e: InterruptedException) { Thread.currentThread().interrupt(); throw e }`.
- **`@Suppress`는 대상 요소에 좁게** — detekt 규칙 억제는 `catch (@Suppress("TooGenericExceptionCaught") e: Exception)`처럼 파라미터·식 단위로 붙인다. 클래스·함수 전체에 붙이지 않는다. 광범위 catch 자체는 경계(스케줄러 루프·Consumer 진입점)에서만 허용한다.

```kotlin
// ✅ Guard clause
fun process(id: Long): Result {
    val entity = repository.find(id) ?: throw NotFoundException()
    if (!entity.isValid()) throw InvalidException()
    return entity.process()
}
```

### 가독성 원칙

코드는 쓰는 시간보다 읽는 시간이 길다. 아래는 위 한도(메서드 길이·depth)에 더해 **읽는 사람이 위에서 아래로 한 번에 이해하는 것**을 기준으로 한다. 등급은 [private-code-review-criteria](./private-code-review-criteria.md)를 따른다 — 축약어는 p2, 그 외 이 소절의 위반은 p3.

- **이름이 설명한다** — 축약어 금지(`ws`·`msg`·`req`·`cfg` → 풀네임). Boolean은 `is`·`has`·`can`·`should` 접두, 컬렉션은 복수형, 단위가 있는 값은 타입(`Duration`) 또는 이름(`timeoutMillis`)에 드러낸다.
- **조건식에 이름을 붙인다** — `&&`·`||`가 3개 이상이거나 부정이 섞인 조건은 설명 변수 또는 Entity 메서드(`rental.isReturnable()`)로 추출한다.
- **플래그 인자 금지** — Boolean 파라미터로 동작이 갈리면 메서드를 둘로 나누거나 enum·sealed로 표현한다 (`sendMail(user, true)` ✗ → `sendWelcomeMail(user)` ✓).
- **Entity·DomainService 메서드 인자는 3개 이하** — 넘으면 Command·값 객체로 묶는다. 생성자(Entity·data class·DI 생성자)는 대상이 아니며 "생성자/함수 호출 포맷" 표를 따른다.
- **명령과 조회를 분리한다** — 상태를 바꾸는 메서드는 계산 결과를 겸해 반환하지 않고, 조회 메서드는 상태를 바꾸지 않는다. 예외: 저장 결과(식별자가 부여된 Entity) 반환, `pullDomainEvents()`.
- **위에서 아래로 읽히게 배치한다 (stepdown)** — 클래스 안 순서는 프로퍼티 → public 메서드 순이고, 각 public 메서드가 호출하는 private 헬퍼는 그 메서드 바로 아래에 둔다. 여러 곳에서 쓰는 헬퍼는 처음 호출하는 메서드 아래에 둔다.
- **중첩을 얕게** — 람다 안의 람다(깊이 2)까지 허용하고, 깊이 3부터는 메서드로 추출한다. `.map {}.filter {}`처럼 이어 붙인 체인은 중첩이 아니다. 값을 만드는 분기는 `if`/`when` **식**으로 쓰고 `else`가 연쇄되는 `var` 재할당을 피한다.
- **주석은 "왜"만** — "무엇"은 이름으로 표현한다. 주석 처리된 코드를 남기지 않고, `TODO`는 티켓 ID를 동반한다. KDoc은 이름만으로 계약이 불분명한 공개 API에 한한다.
- **죽은 코드를 남기지 않는다** — 미사용 import·메서드·파라미터·분기는 같은 PR에서 지운다.
- **구현 중복은 세 번째에서 추출한다** — 두 번째 중복은 허용하고, 우연히 닮은 코드를 억지로 공통화하지 않는다. 단 **같은 비즈니스 정책(검증·계산·상태 전이)의 중복은 두 번째에서 바로** Entity·DomainService로 모은다 — 정책이 두 곳에서 갈라지는 것을 막기 위해서다.
- **구현 클래스(테스트 제외)가 300줄을 넘으면 책임 분리를 검토**하고, 유지한다면 PR 본문 "추가 유의사항"에 근거를 남긴다.
- **테스트도 읽혀야 한다** — 테스트 하나는 행위 하나만 검증하고, 이름은 행위를 문장으로 서술한다. 입력·기대 값은 이름 있는 fixture로 두며 Given/When/Then 구획을 구분한다.

```kotlin
// ❌ 조건이 암호 / 플래그 인자
if (rental.status == RentalStatus.RENTED && !rental.isOverdue || rental.renterId == requesterId) { ... }
notify(renterId, true)

// ✅ 조건에 이름 / 의도가 드러나는 메서드
if (rental.isReturnableBy(requesterId)) { ... }   // 다른 도메인은 ID(Long)만 받는다
notifyReturnCompleted(renterId)
```

## 생성자/함수 호출 포맷

| 조건 | 스타일 |
|---|---|
| 파라미터 5개 이하 + 타입 전부 다름 | namedArgument 없이 한 줄 |
| 파라미터 5개 이하 + 타입 중복 | namedArgument + 한 줄씩 개행 |
| 파라미터 5개 초과 | namedArgument + 한 줄씩 개행 |

## QueryDSL

- `@Query` 금지 — CustomRepository interface + RepositoryImpl (QueryDSL) 패턴
- JpaRepository는 기본 CRUD만, 복잡 쿼리는 CustomRepositoryImpl에

## JSON 컬럼

- `@Lob` 금지 → `@Type(JsonStringType::class)` (hypersistence-utils, 없으면 의존성 추가)
- `ObjectMapper` 직접 사용 금지
- 구조 있는 데이터(snapshot·config·payload)를 raw `String`·`Map<String, Any>`로 보유 금지 → 도메인 의미를 담은 data class로 타입화 + `@Type(JsonStringType::class)` 매핑

## Kafka Consumer

- **위치**: presentation layer (`~EventWorker.kt`)
- `ConsumerRecord<String, String>` 금지 → DTO 직접 매핑, `JsonDeserializer` + `trusted.packages` 설정
- Consumer에서 Repository / DomainService 직접 호출 금지 → **UseCase 경유**

```kotlin
@Component
class PlanChangedEventWorker(
    private val planChangedUseCase: PlanChangedUseCase,
) {
    @KafkaListener(topics = ["event.plan.plan.v1"])   // plan 서브도메인, key=plan PK. changed는 payload 변이
    fun consume(event: PlanChangedEvent) {
        planChangedUseCase.execute(event.toCommand())
    }
}
```

## Null 안전

- `!!` 절대 금지 — `requireNotNull`, `?:`, `?.let`으로 대체
- **`Optional<T>` 반환 금지** — Java 관례 유입 차단. "없을 수 있음"은 Kotlin nullable(`T?`)로 표현한다. Repository 조회도 `fun findBy(id: Long): Rental?` — `Optional<Rental>` ✗. Spring Data가 `Optional`을 반환하는 파생 쿼리는 RepositoryImpl에서 `.orElse(null)` 등으로 즉시 풀어 도메인 interface 밖으로 새지 않게 한다.
- nullable이 필요 없으면 non-null로 선언

## 필수 테스트 레이어

> **테스트 프레임워크는 무조건 Kotest.** 신규 테스트에 JUnit 금지 — 전 레이어에서 Kotest(BehaviorSpec/DescribeSpec/FunSpec)로 작성한다. TDD 사이클(RED → GREEN → REFACTOR)을 따른다.

| 레이어 | 대상 | 타입 | 도구 |
|---|---|---|---|
| domain | Entity, DomainService | 단위 | Kotest BehaviorSpec + MockK |
| application | UseCase | 단위 | Kotest + MockK (DomainService 모킹) |
| infrastructure | Repository·Gateway·DomainEventPublisher 구현 | 통합 | Kotest + TestContainers (MySQL/Redis/Kafka) |
| presentation | Controller, EventWorker, EventListener, Scheduler | 통합 | Kotest + MockMvc/WebTestClient + TestContainers |
| scenario | E2E 비즈니스 플로우 | 시나리오 통합 | 전체 시나리오 (가입→등록→대여→반납 등) |

- 실 DB 없이 Mock만 작성한 통합 테스트는 테스트 누락과 동일하게 취급 (p2)

## 티켓 사이즈

- S: ~200줄 (구현 코드 기준, 테스트 제외) / M: ~400줄 / L: ~800줄 (초과 시 분할)

## 패키지 통합·이전 시 적용 원칙

패키지 리네임/통합은 아키텍처 정리 기회다.

### 금지
- **typealias 호환 layer 신규 생성 금지** — `*TypeAliases.kt`/`*Compat.kt`/`*Aliases.kt` 금지. 호출부 import를 같은 티켓에서 100% 갱신
- **단순 디렉토리 이동만 하는 티켓 금지**

### 필수
1. `interface *Port` / `*Adapter` 발견 시 제거 — Repository/Gateway 직접 주입 전환
2. 단순 위임 Adapter 제거 — DomainService로 책임 흡수
3. Anemic Entity → Rich Domain Model 재배치
4. 호출부 import 100% 갱신 — 구 디렉토리 0 파일

### 검증
```bash
find <module>/src -path '*<old-package-path>*' -name '*.kt' | wc -l          # → 0
grep -rn "interface .*Port" <module>/src/main --include="*.kt"               # → 0건
find <module>/src -name "*TypeAliases.kt" -o -name "*Compat.kt" | wc -l      # → 0
```

## 참고 문서

- [private-be-architecture-rule](./private-be-architecture-rule.md) — 이벤트 기반 아키텍처 (Layer 1 ApplicationEvent / Layer 2 Kafka 판단)
- [private-tdd](./private-tdd.md) — 기술 설계 문서 구조
- [private-ticket](./private-ticket.md) — 티켓 작성 규약
- [private-code-review-criteria](./private-code-review-criteria.md) — 리뷰 등급·verdict

## 사용자 명시 규칙 — 작성 시작부터 필수

사용자 명시 규칙은 설계·선례보다 우선하며 첫 구현·테스트 작성부터 적용한다. 리뷰 직전에만 맞추는 절차가 아니다.

- Kotlin 본문에서 타입·애노테이션·호출의 FQCN을 금지한다. `package`·`import`와 명시적 `as` alias는 허용한다. 테스트도 동일하다.
- 일반 production 읽기·CRUD는 Spring Data JPA/QueryDSL로 구현한다. JdbcTemplate은 성능·대상 건수·SQL·트랜잭션 근거가 기록된 bulk insert/update만 예외다. 일반 SELECT는 예외가 아니다.
- Filter는 presentation 레이어의 별도 소스 파일에 둔다. Controller와 같은 파일에 선언하지 않는다.
- 새 소스 주석·DB COMMENT·새 Git 커밋 메시지와 최종 squash 메시지는 한글로 작성한다. 기술 식별자·프로토콜·라이브러리 토큰은 유지한다. 기존 병합 migration 체크섬을 바꾸지 않고 후속 migration으로 COMMENT를 보정한다.
- 실제 스키마 검증용 `src/test`의 raw JDBC는 production 일반 조회와 구분한다. 테스트라는 이름으로 production 조회 구현을 숨기지 않는다.

### 자동 검사 범위와 수동 확인

`hooks/lib/private-forbidden-patterns.py`는 입력 content/new_string/edits의 Kotlin 조각을 검사한다. 중첩 블록 주석·행 주석·일반/삼중 문자열·문자 리터럴을 마스킹한 뒤 import/package를 제외한다. 본문 org/com/jakarta/java/javax/kotlin/kotlinx 루트 참조를 검출한다. 식별자를 통째로 토큰화하고 앞선 점이 있는 속성 체인은 패키지 시작에서 제외하므로 `BootstrapApplication::class.java.classLoader`와 공백·줄바꿈을 포함한 같은 속성 접근을 허용한다. 루트 뒤 대문자 타입 또는 다음 점으로 이어지는 패키지 경로를 검사하며, `kotlin.setSrcDirs(...)` 같은 소문자 단일 멤버 DSL 호출은 허용한다. 소문자 타입·루트 직속 소문자 함수와 실제 DSL 수신 객체의 의미 구분은 수동 확인한다. 사용자 패키지, 문자열 보간 내부 코드는 수동 확인한다. 해당 루트와 같은 이름의 객체 참조는 오탐 가능하므로 import alias로 의도를 명확히 한다.

class/object 이름이 Filter로 끝나면 presentation 경로를 요구하고 Controller 접미 선언과 동일 입력에 있으면 차단한다. 다른 이름의 Filter 구현·typealias·분할 Edit에서 기존 선언과의 결합은 전체 파일 수동 확인 대상이다.

production 입력에 JdbcTemplate/NamedParameterJdbcTemplate 토큰과 query 계열/execute/update 호출이 함께 있으면 차단한다. batchUpdate는 자동 허용 경계일 뿐 bulk 정당성 승인이 아니다. 별칭·확장함수·위임·다른 파일의 주입·SQL 동적 구성은 해석하지 않는다. 호출 대상의 의미와 bulk SQL이 INSERT/UPDATE인지, 일반 조회 우회 여부는 작업자가 전체 파일·호출부·SQL과 근거를 직접 확인한다. 한글 주석/COMMENT/커밋의 의미도 수동 확인한다.

검사 통과만으로 규칙 전체 자동 강제를 주장하지 않는다. 지원하지 않는 구조와 불완전 Edit는 작업자가 전체 파일을 읽어 네 규칙 체크 결과를 기록하고, 판별 불가하면 진행을 중단하여 조율자에게 구체 코드와 질문을 보낸다. native bridge는 apply_patch 조각을 전달하므로 같은 한계가 있고, fallback은 전체 파일 content를 검사기에 전달한 뒤 수동 확인을 수행한다. 명시 사용자 규칙은 private-allow로 면제하지 않는다.

### 닫힌 도메인 상태 타입

닫힌 도메인 상태는 Kotlin `enum class`로 명확히 표현한다. BE01의 `status: String` 같은 raw String 상태는 금지한다. DTO·도메인·JPA 사이에 명시적 매핑을 두며 wire 상태 문자열은 직렬화 결과일 뿐 Kotlin raw String 상태를 허용하는 근거가 아니다. MySQL ENUM 금지는 유지하고 DB에는 VARCHAR로 저장한다. 동적 외부 provider 코드·오류 메시지 등 모든 String을 상태로 추정하여 금지하지 않는다. 현재 검사기는 필드 의미·AST 타입을 해석하지 않으므로 이 규칙은 자동 검증하지 않으며 리뷰에서 실제 status 필드의 닫힌 값 집합과 매핑을 확인한다.

## DB 비즈니스 규칙 책임 — 사용자 최신 지시

DB CHECK 제약과 stored procedure로 비즈니스 규칙을 구현하지 않는다. 검증을 제거하는 것이 아니라 BE Domain/UseCase 또는 소유 이벤트 핸들러로 책임과 테스트를 이관한다. PK·NOT NULL·자연키 UNIQUE 인덱스와 영구 멱등·원자성은 유지한다. 기존 병합 SQL은 체크섬을 보존하고 후속 DROP CHECK 정리 migration을 추가한다. MySQL ENUM 금지·VARCHAR 저장과 Kotlin enum class 상태 매핑을 유지한다.

누적 사용자 규칙의 정본은 [BE 컨벤션](./private-be-code-convention.md)의 "사용자 명시 규칙"이며 DB 작업도 최초 로딩 시 함께 읽는다. 본문 FQCN 금지/import 허용, 일반 CRUD JPA/QueryDSL·JDBC bulk 한정, presentation Filter 별도 파일, 한글 DB COMMENT·소스 주석·새 커밋을 처음부터 적용한다.

SQL 검사기는 입력 조각의 CREATE/ALTER부터 세미콜론 이전 CHECK 괄호와 CREATE [OR REPLACE] PROCEDURE를 검출한다. 주석·리터럴은 제외하고 DROP CHECK는 허용한다. 동적 SQL·방언별 DEFINER/구분자·파일 간 조합은 자동 보장하지 않으므로 전체 migration을 읽어 수동 확인한다.


## FE와 BE 업무 책임 경계 — 사용자 명시 규칙

모든 비즈니스 로직은 백엔드가 처리한다. 도메인 규칙과 불변식은 Entity/VO/DomainService에 캡슐화하고, 업무 흐름·트랜잭션·교차 컨텍스트 조합은 application UseCase 또는 소유 이벤트 핸들러가 담당한다. FE 컴포넌트·훅·유틸·스토어에 계산·권한·권리·한도·신선도·상태 전이·실행 판단을 맡기거나 같은 규칙을 복제하지 않는다. DB CHECK·procedure로 업무 책임을 옮기는 것도 금지한다.

BE는 클라이언트의 계산값·권한 플래그·상태 주장·버튼 비활성화·입력 검증을 신뢰하지 않고 원 입력과 권위 있는 저장 상태로 독립 검증한다. 필요한 계산 결과·확정 상태·허용 동작·거부 사유는 명시적 응답 계약으로 제공하고 FE는 표시한다. BE 계약이 빠져 있으면 FE 임시 업무 로직 대신 BE 소유 티켓에 계약과 테스트를 추가한다.

FE의 전송 스키마 확인·직렬화·손실 없는 표현·표시 형식·화면 상태는 이관할 비즈니스 판단과 구분한다. 입력 원문·식별자·시각·서버 확정 결과를 손실 없이 전달하는 기술 방어를 제거하지 않는다. 서버 직접 요청과 변조·오래된 입력에도 업무 규칙이 유지되는 BE 테스트를 작성한다. FE의 상세 기준은 [FE 컨벤션](./private-fe-convention.md)의 해당 절을 따른다.
