# Scope

## Authorization

authorized: true
authorization_reference: "local://operator-owned-container/127.0.0.1:3000"
program: "OWASP Juice Shop (local, operator-owned instance)"
platform: "local"

## Rate limits

rps: 5
concurrency: 2
max_requests_per_minute: 300
max_retries: 2
timeout: 15

## In scope

- http://127.0.0.1:3000
- 127.0.0.1

## Out of scope

- Denial_of_service
- Brute_force_or_credential_stuffing
- Destructive_or_state_changing_tests_without_justification
- Testing_any_host_other_than_the_local_instance

## Rules

- Only the local container on 127.0.0.1:3000 is in scope.
- GET/HEAD only unless a state change is explicitly justified and non-destructive.
- No DoS, no brute force, no bulk data extraction.

## Notes

Operator-owned Juice Shop container started locally for hypothesis-driven web
testing. Authorization is inherent: the operator controls the instance and its data.
