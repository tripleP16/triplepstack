---
version: java
checked: 25
news: https://openjdk.org/projects/jdk/
match:
  - pom.xml
  - build.gradle
  - build.gradle.kts
  - settings.gradle.kts
---
# Java and Kotlin (JVM)

Checked against Java 25 (LTS), Kotlin 2.3 and Spring Boot 4.0.

## Check with
The project's own commands first. Otherwise `./mvnw -q verify` or `./gradlew check`, which run the tests and the configured linters.

## Avoid, and do this instead
- **SQL or JPQL built by string concatenation.** Use bound parameters (`:name`, `?`) or the Criteria API.
- **`@Transactional` on a private method, or called from the same class.** Spring's proxy never sees the call, so there is no transaction. Put it on a public method of another bean.
- **Lazy relations read in a loop** (the N+1 query). Fetch them with a `JOIN FETCH` query or an `@EntityGraph`.
- **HTTP clients without timeouts** (`new RestTemplate()`, a bare `HttpClient`). Set connect and read timeouts; prefer `RestClient` with a configured request factory.
- **`Optional.get()`** without a check. Use `orElseThrow()` with a clear exception, or `map`/`orElse`.
- **Field injection (`@Autowired` on fields).** Use constructor injection so the dependency is explicit and testable.
- **Kotlin `!!`.** It turns a null into a crash far from its cause. Use `?.`, `?:` or `requireNotNull(x) { "why" }`.
- **Blocking calls inside a coroutine** (JDBC, `Thread.sleep`, file I/O). Wrap them in `withContext(Dispatchers.IO)`, or use `delay`.
- **Catching `Exception` and logging it only.** Catch the exceptions you can handle; rethrow or translate the rest.

## Before 17
- Records need Java 16 and sealed classes Java 17. Write final classes with `equals`/`hashCode` instead.

## From 21
- Virtual threads are final: for blocking I/O, use `Executors.newVirtualThreadPerTaskExecutor()` instead of a large platform thread pool, and never pool virtual threads. Pattern matching for `switch` and record patterns are final too.

## From 21, before 24
- A virtual thread that blocks inside `synchronized` pins its carrier thread. Guard long blocking calls with a `ReentrantLock` instead.

## From 25
- Scoped values are final: prefer `ScopedValue` to `ThreadLocal` for per-request context, above all with virtual threads.
