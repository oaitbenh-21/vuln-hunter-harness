# Program

program: "juice shop"
platform: "private"

## Description

OWASP Juice Shop — a deliberately vulnerable training application running locally at
http://localhost:8081. The goal is to find and prove the highest-signal security
weaknesses: injection (SQL, XXE, SSRF), broken access control (IDOR, admin surfaces,
mass assignment), JWT/token tampering, sensitive data exposure and XSS.

Read `challenges.md` in this directory for the endpoint → technique map and the
high-difficulty (5–6 star) classes to prioritize. Payload wordlists live under
`wordlists/payloads/`.

_Managed by VulnHunter Web._
