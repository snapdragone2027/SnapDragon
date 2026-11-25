# Security Policy

## Reporting a vulnerability

Do not publish exploit details, credentials, personal data, or live attack traffic in public issues. Report suspected vulnerabilities privately to the repository owner through GitHub's private vulnerability reporting feature, if enabled.

Include the affected component, impact, reproducible steps, and any relevant sanitized logs. Do not access data that is not yours, disrupt service, or test against third-party systems.

## Scope

This policy covers the SnapDragon source code and infrastructure that the project owner controls. It does not authorize testing against legacy SnapTube services, ad networks, hosting providers, or other third parties.

## Response principles

- Treat credible reports as security incidents until triaged.
- Revoke exposed sessions and credentials; rotate secrets through the secret manager.
- Preserve relevant audit and infrastructure logs.
- Patch and verify the issue before communicating resolution.
- Do not claim the platform is secure solely because automated checks pass.
