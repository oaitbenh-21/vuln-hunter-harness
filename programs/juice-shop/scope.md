# Scope

## Authorization

authorized: true
local_lab: true
authorization_reference: ""
program: "Juice Shop Assessment"
platform: "private"

## Rate limits

rps: 5
concurrency: 3
max_requests_per_minute: 120
max_retries: 2
timeout: 15

## In scope

- http://localhost:8089/
- http://localhost:8089/*

## Out of scope

- (none)
