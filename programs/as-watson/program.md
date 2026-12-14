# Program

program: "AS Watson Bug Bounty"
platform: "Intigriti"

## Description

AS Watson Bug Bounty Program hosted on Intigriti.

Primary focus:
- E-commerce payment and order flows
- Authorization vulnerabilities in APIs and microservices
- Customer data exposure
- Account security and access control
- Checkout and order process abuse
- Critical infrastructure and backend security

Testing must comply with the official program scope and rules of engagement.

Required HTTP header:
X-Intigriti-Username: YOUR_INTIGRITI_USERNAME

Required User-Agent: must contain "intigriti".

Automated tooling limit: maximum 5 requests per second.

Avoid brute force, DoS, spam, social engineering, and all explicitly excluded vulnerability classes.

_Managed by VulnHunter Web._
