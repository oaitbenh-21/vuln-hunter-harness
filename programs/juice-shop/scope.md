# Scope

## Authorization

authorized: true
authorization_reference: ""
program: "Juice Shop"
platform: "private"

## Rate limits

rps: 100
concurrency: 50
max_requests_per_minute: 1000
max_retries: 2
timeout: 15

## In scope

- http::/localhost:8081/*
- http::/localhost:8081/

## Out of scope

- (none)
