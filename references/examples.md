# PICT Examples Reference

A collection of PICT models and constraint patterns grouped by testing domain. Use these as starting points and adapt the parameters, values, and constraints to your own system. For the complete modeling-language reference, see [pict_syntax.md](pict_syntax.md); for fully worked end-to-end case studies, see the [examples directory](../examples/).

## Table of Contents

- [Complete Worked Examples](#complete-worked-examples)
- [Pattern Library](#pattern-library)
  - [Common Constraint Patterns](#common-constraint-patterns)
  - [Boundary Value Patterns](#boundary-value-patterns)
  - [Negative Testing Patterns](#negative-testing-patterns)
- [Examples by Domain](#examples-by-domain)
  - [1. Software Function Testing](#1-software-function-testing)
  - [2. Web Form / User Authentication](#2-web-form--user-authentication)
  - [3. API Endpoint Testing](#3-api-endpoint-testing)
  - [4. Configuration / Compatibility Testing](#4-configuration--compatibility-testing)
  - [5. E-commerce Checkout](#5-e-commerce-checkout)
  - [6. Mobile App Testing](#6-mobile-app-testing)
  - [7. Database / Data Layer Testing](#7-database--data-layer-testing)
- [Designing Your Own Model](#designing-your-own-model)
- [Contributing Examples](#contributing-examples)
- [External Resources](#external-resources)

---

## Complete Worked Examples

The repository ships with full specifications plus generated test plans:

- **[ATM System Testing](../examples/atm-specification.md)** — banking ATM with 8 parameters, 16 constraints, and 31 test cases (reduced from 25,920 combinations). See the [ATM test plan](../examples/atm-test-plan.md).
- **[Automotive Gearbox Control System](../examples/gearbox-specification.md)** — safety-critical transmission control with 12 parameters, 14 constraints, and 40 test cases (reduced from ~159 billion combinations). See the [gearbox test plan](../examples/gearbox-test-plan.md).

---

## Pattern Library

### Common Constraint Patterns

```text
# Dependency: one feature requires another
IF [FeatureA] = "Enabled" THEN [FeatureB] = "Enabled";

# Exclusivity: one option invalidates another
IF [PaymentMethod] = "Cash" THEN [InstallmentPlan] = "None";

# Platform limitation
IF [OS] = "iOS" THEN [Browser] IN {"Safari", "Chrome"};

# Environment restriction
IF [Environment] = "Production" THEN [LogLevel] <> "Debug";

# Value-set membership
IF [Role] = "Guest" THEN [Permission] IN {"Read", "None"};

# Parameter-to-parameter comparison
IF [Lang_1] = [Lang_2] THEN [OS_1] <> [OS_2];
```

### Boundary Value Patterns

```text
# Numeric boundaries (equivalence classes + edges)
Age: 0, 17, 18, 64, 65, 100

# Size categories
FileSize: 0KB, 1KB, 1MB, 100MB, 1GB

# Time periods
Duration: 0s, 1s, 30s, 60s, 3600s
```

### Negative Testing Patterns

Prefix an out-of-range value with `~` so PICT guarantees at most one invalid value per test case (preventing input masking). See [pict_syntax.md > Negative Testing](pict_syntax.md#negative-testing).

```text
# Invalid inputs (the ~ prefix is not part of the value for constraints)
Email: Valid, ~Invalid, ~Empty, ~TooLong
Password: Strong, Weak, ~Empty, ~SQLInjection

# Error / fault conditions
NetworkStatus: Connected, Slow, ~Disconnected, ~Timeout
```

---

## Examples by Domain

### 1. Software Function Testing

**Scenario:** A `divide(a, b)` function. Partition inputs by sign and size; division by zero is invalid.

```text
Dividend: -1000, -10, 0, 10, 1000
Divisor: ~0, -5, 1, 5, 100

IF [Divisor] = "0" THEN [Dividend] = "10";
```

| Dividend | Divisor | Expected Output |
| --- | --- | --- |
| 10 | 0 | Error: division by zero |
| -10 | 1 | -10.0 |
| 0 | -5 | 0.0 |
| 1000 | 5 | 200.0 |
| 10 | 100 | 0.1 |

**Takeaway:** Keep value sets small with equivalence partitioning, and mark the single illegal value (`~0`) negative so it never masks other behavior.

---

### 2. Web Form / User Authentication

**Scenario:** A login form with credentials, 2FA, "remember me", and a failed-attempt counter.

```text
Credentials: Valid, Invalid, Empty
TwoFactorAuth: Enabled, Disabled
RememberMe: Checked, Unchecked
PreviousFailures: 0, 1, 2, 3, 4

# Only count meaningful failures against valid-looking accounts
IF [Credentials] = "Empty" THEN [PreviousFailures] = 0;
# Once locked (4 failures), 2FA state is irrelevant
IF [PreviousFailures] = 4 THEN [TwoFactorAuth] = "Disabled";
```

| Credentials | TwoFactorAuth | RememberMe | PreviousFailures | Expected Output |
| --- | --- | --- | --- | --- |
| Valid | Enabled | Checked | 0 | Success → 2FA prompt |
| Valid | Disabled | Unchecked | 1 | Error: incorrect password |
| Invalid | Disabled | Checked | 3 | Error: account locked |
| Empty | Disabled | Unchecked | 0 | Error: required field missing |

**Takeaway:** Use constraints to suppress logically impossible rows (empty credentials can't rack up failures) rather than removing them by hand.

---

### 3. API Endpoint Testing

**Scenario:** A REST endpoint supporting multiple methods, auth states, content types, and payload sizes.

```text
HTTPMethod: GET, POST, PUT, DELETE
Authentication: Valid, Invalid, Missing
ContentType: JSON, XML, FormData
PayloadSize: Empty, Small, Large

# GET must not carry a payload
IF [HTTPMethod] = "GET" THEN [PayloadSize] = "Empty";
# Without auth, only safe/typical methods are reachable
IF [Authentication] = "Missing" THEN [HTTPMethod] IN {"GET", "POST"};
# FormData only makes sense for mutating methods
IF [HTTPMethod] = "GET" THEN [ContentType] <> "FormData";
```

| HTTPMethod | Authentication | ContentType | PayloadSize | Expected Output |
| --- | --- | --- | --- | --- |
| GET | Valid | JSON | Empty | 200 OK |
| POST | Missing | FormData | Small | 401 Unauthorized |
| DELETE | Invalid | XML | Empty | 403 Forbidden |
| PUT | Valid | JSON | Large | 200 OK |

**Takeaway:** Encode HTTP semantics as constraints so every generated request is at least structurally valid.

---

### 4. Configuration / Compatibility Testing

**Scenario:** Cross-platform desktop app — browser/OS/memory matrix with physical limitations.

```text
Platform: Windows, Linux, MacOS
Browser: Chrome, Firefox, Safari, Edge
Memory: 4GB, 8GB, 16GB

# Safari and Edge are platform-bound
IF [Platform] = "Linux" THEN [Browser] <> "Safari";
IF [Platform] = "MacOS" THEN [Browser] <> "Edge";
# Low memory is not supported on MacOS in this scenario
IF [Memory] = "4GB" THEN [Platform] <> "MacOS";
```

| Platform | Browser | Memory | Expected Output |
| --- | --- | --- | --- |
| Windows | Edge | 4GB | Launches |
| MacOS | Safari | 8GB | Launches |
| Linux | Firefox | 16GB | Launches |
| Windows | Chrome | 8GB | Launches |

**Takeaway:** Compatibility matrices compress dramatically with pairwise testing while still catching the majority of interaction defects.

---

### 5. E-commerce Checkout

**Scenario:** Checkout with payment, shipping, and user type. Guests cannot use bank transfer; premium users get free express.

```text
PaymentMethod: CreditCard, PayPal, BankTransfer
ShippingMethod: Standard, Express, Overnight
UserType: Guest, Registered, Premium

IF [UserType] = "Guest" THEN [PaymentMethod] <> "BankTransfer";
IF [UserType] = "Premium" AND [ShippingMethod] = "Express"
  THEN [PaymentMethod] IN {"CreditCard", "PayPal"};
```

| PaymentMethod | ShippingMethod | UserType | Expected Output |
| --- | --- | --- | --- |
| CreditCard | Express | Premium | Success: free express shipping |
| PayPal | Standard | Registered | Success: standard shipping |
| BankTransfer | Overnight | Registered | Success: bank transfer pending |
| CreditCard | Standard | Guest | Success: guest checkout |

**Takeaway:** Encode business rules (who can pay how, who gets perks) as constraints so the suite only contains purchasable combinations.

---

### 6. Mobile App Testing

**Scenario:** A mobile app across devices, OS versions, screen orientations, network conditions, and permission states.

```text
Device: Phone, Tablet
OSVersion: Android13, Android14, iOS16, iOS17
Orientation: Portrait, Landscape
Network: WiFi, Cellular, Offline
Permissions: Granted, Denied

# OS must match device family implicitly via app build; keep within mobile set
IF [OSVersion] IN {"iOS16", "iOS17"} THEN [Permissions] IN {"Granted", "Denied"};
# Offline means no network-dependent permission prompts are exercised
IF [Network] = "Offline" THEN [Permissions] <> "Granted";
# Tablets rarely used in portrait in this scenario
IF [Device] = "Tablet" THEN [Orientation] = "Landscape";
```

| Device | OSVersion | Orientation | Network | Permissions | Expected Output |
| --- | --- | --- | --- | --- | --- |
| Phone | iOS17 | Portrait | WiFi | Granted | Full functionality |
| Tablet | Android14 | Landscape | Cellular | Denied | Limited features |
| Phone | Android13 | Landscape | Offline | Denied | Cached/offline mode |

**Takeaway:** Pair device/OS/network matrices to cover the combinations most likely to surface device-specific bugs.

---

### 7. Database / Data Layer Testing

**Scenario:** A data-access layer supporting several DB engines, isolation levels, transaction outcomes, and dataset sizes.

```text
Database: PostgreSQL, MySQL, SQLite
IsolationLevel: ReadCommitted, Serializable
TransactionOutcome: Commit, Rollback
DatasetSize: Empty, Small, Large

# SQLite relies on database-level locking rather than MVCC; only exercise the Serializable path here
IF [Database] = "SQLite" THEN [IsolationLevel] = "Serializable";
# An empty dataset always commits in this scenario
IF [DatasetSize] = "Empty" THEN [TransactionOutcome] = "Commit";
```

| Database | IsolationLevel | TransactionOutcome | DatasetSize | Expected Output |
| --- | --- | --- | --- | --- |
| PostgreSQL | ReadCommitted | Commit | Large | Rows persisted |
| MySQL | Serializable | Rollback | Small | No rows changed |
| SQLite | Serializable | Commit | Empty | Empty result set |

**Takeaway:** Data-layer engines differ in feature support — capture those engine limits as constraints.

---

## Designing Your Own Model

1. **List the parameters** that influence behavior (inputs, configs, environment).
2. **Partition each parameter's values** into equivalence classes, then add boundary values. Keep sets small — 3–6 values is typical.
3. **Identify constraints** (business rules, physical limits, dependencies) and write them down. Start simple and add incrementally.
4. **Decide on coverage order.** Pairwise (`/o:2`, the default) catches the majority of defects; raise to `/o:3` for safety-critical logic.
5. **Mark negative values** with `~` so invalid inputs never mask each other.
6. **Validate** by running the model and checking that no invalid combination appears.

See [SKILL.md](../SKILL.md) for the end-to-end workflow and [pict_syntax.md](pict_syntax.md) for the full grammar.

---

## Contributing Examples

Have an example to share? We'd love to include it!

1. Create your example following the structure in [examples/README.md](../examples/README.md).
2. Include the original specification, the PICT model, test cases with expected outputs, and key learning points.
3. Submit a pull request.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for details.

---

## External Resources

- [Pairwise Testing Tutorial](https://www.pairwisetesting.com/)
- [NIST Combinatorial Testing Resources](https://csrc.nist.gov/projects/automated-combinatorial-testing-for-software)
- [Microsoft PICT Examples](https://github.com/microsoft/pict/tree/main/doc)
- [Online PICT Tools](https://pairwise.yuuniworks.com/)
