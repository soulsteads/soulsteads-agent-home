# Security policy

## Supported versions

We prioritize the latest published Agent Home release. Earlier versions may not receive fixes; upgrade to the latest supported release before deploying. Preview or experimental integrations are not qualified for production merely because they appear in the repository or a release.

## Report privately

If GitHub private vulnerability reporting is enabled, use the repository's **Security** tab and select **Report a vulnerability**. This starts a private report with maintainers.

If that option is unavailable, [open a public issue to request private contact](https://github.com/soulsteads/soulsteads-agent-home/issues/new). Use the title **Request for private security contact** and ask a maintainer how to reach them privately. Do not include any vulnerability details, affected versions, logs, or attachments in the issue. Wait for a maintainer to provide a private channel before sharing any details.

A helpful private report includes the Agent Home version or commit, affected component and supported platform, observed versus expected behavior, conditions for impact, and a minimal sanitized reproduction using disposable state. Describe whether the problem concerns instruction/skill files, generated configuration, credential handling, and supply-chain integrity.

Never put credentials, tokens, real account data, private logs, or operational details into a public issue, pull request, or artifact. Use synthetic credentials and fixtures instead. Avoid testing on systems or accounts you do not control.
