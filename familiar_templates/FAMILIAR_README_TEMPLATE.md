# {{FAMILIAR_NAME}} - {{PROJECT_NAME}}

This is a **Familiar** — a small, self-contained webapp. This README is the only
documentation for this project, and it lives only in this folder. Nothing about how
this app works, is deployed, or is edited depends on any other codebase, and nothing
outside this folder depends on this app's contents either.

## What this is

`{{FAMILIAR_NAME}} - {{PROJECT_NAME}}` is served at its own URL:

- **{{SUBDOMAIN}}**

Everything under this folder — `index.html`, plus any `.css`/`.js`/image/font files you
add — is served exactly as-is at that URL. There is no build step, no server-side code,
and no database. If your app needs to remember anything between visits, use the
browser's own `localStorage` or `IndexedDB` — there is no server-side persistence here.

## How to edit this app

Just edit the files in this folder directly:

- `index.html` is the entry point — whatever is at this path is what visitors see.
- Add `.css`/`.js`/image files alongside it and reference them normally
  (`<link rel="stylesheet" href="style.css">`, `<script src="app.js">`, etc.).
- Inline `<style>` and `<script>` tags work fine too — you don't need separate files for
  a small app.

## This folder is its own git repository

This folder was initialized as its own plain git repository, independent of any parent
project. Use ordinary git commands here (`git add`, `git commit`, `git log`, etc.) if you
want version history. There's no submodule relationship, no branch discipline, and no
push destination set up by default — that's entirely up to you.

## A note on scope

This README, and this folder, are meant to be complete on their own. If you ever move or
copy this folder somewhere else, everything in it should still make sense and still
work — nothing here should ever need to "phone home" to wherever it was originally
created.
