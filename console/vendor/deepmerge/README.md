# deepmerge 4.3.1, patched

A copy of [deepmerge](https://github.com/TehShrike/deepmerge) 4.3.1 (`dist/cjs.js`, MIT,
see `license.txt`) with one change: `mergeObject` writes the key `__proto__` with
`Object.defineProperty`, so a merged object cannot get an attacker-chosen prototype
(GHSA-gcqx-w48m-w2h4). deepmerge has no release with a fix. `vite-plugin-svelte` uses it
at build time, and `package.json` points to this copy through `overrides`.

Remove this folder and the override when deepmerge publishes a fixed release.
