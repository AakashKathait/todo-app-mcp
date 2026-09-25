# 03: Service context and test harness

**What to build:** Prefactoring for everything that follows. Every service call takes a **context** carrying:
- **Source**: web or Claude.
- **Clock**: supplies "now" and "today".
- **Publisher**: announces changes.
- **Actor**: optional until ticket 04 fills it in.

The REST adapter builds the context with Source = web, and the MCP adapter builds it with Source = Claude. The service stops reading the system clock directly. In production the publisher does nothing until ticket 05.

This ticket also stands up the testing seam agreed in the spec:
- A dedicated `tasks_test` database on the local Supabase stack.
- A guard that refuses to run tests unless the database URL points at it.
- The first service-layer tests.
- A thin MCP tool-level test harness.

The project owner's global hook blocks agents from running the test runner, so agents write the tests and the owner runs them.

**Blocked by:** 02 (Rename Todo to Task everywhere).

**Status:** ready-for-agent

- [x] Every service function takes a context. The REST and MCP adapters set Source correctly
- [x] No service code reads the system clock. Overdue and due-today come from the context's clock
- [x] Tests can supply a fixed clock and a recording publisher
- [x] Running the tests against any database other than the test database fails immediately, before touching data
- [x] The service tests cover create, update (including partial updates and clearing a field), list filters, search ranking and stats. They check results only through service reads
- [x] The MCP harness calls at least one tool the way a client would, and checks both a success and a readable tool error
- [x] The README says how to create the test database and run the tests
