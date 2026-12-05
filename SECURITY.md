# Security policy

## Supported versions

Security fixes go into the latest 1.x release. Upgrade to it to receive them; every 1.x release keeps the v1 schemas, so the upgrade needs no change to the files.

## Report a vulnerability

Report it privately through GitHub: on the repository page, open **Security**, then **Report a vulnerability**. Do not open a public issue. Include the dkoi version, the command or configuration, and what an attacker can do.

## What dkoi is for

dkoi is a simulator for development and test networks. Its REST and WebSocket API require a token only when `DKOI_API_TOKEN` is set, its OPC UA server uses no security policy and allows anonymous sign-in unless the project sets them, and it listens on all interfaces unless the project or `--host` says otherwise. Do not expose it to an untrusted network.
