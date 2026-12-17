# Scope

## Authorization

authorized: true
authorization_reference: "https://app.intigriti.com/researcher/programs/exoscale/excoscalebugbounty/detail"
program: "Exoscale / Exoscale Bug Bounty"
platform: "Intigriti"

## Rate limits

rps: 5
concurrency: 3
max_requests_per_minute: 120
max_retries: 2
timeout: 15

## In scope

- https://portal.exoscale.com/
- https://api-*exoscale.com/v2
- https://sos-*.exo.io
- https://sks-*.exo.io
- *.internal.exoscale.ch
- https://www.exoscale.com/
- https://community.exoscale.com/

## Out of scope

- https://changelog.exoscale.com/
- https://exoscalestatus.com/
- https://academy.exoscale.com/
- https://jobs.exoscale.com/
