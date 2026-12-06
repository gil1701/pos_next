# Skill: Preserve ERPNext's standard permission matrix

## When to use

Use this playbook when an app adds `Custom DocPerm` fixtures or when a Desk button is missing even though the expected role is assigned. It is especially relevant if Frappe metadata shows only app-defined roles while the underlying `DocPerm` table still contains ERPNext's standard role rows.

## Root cause pattern

Frappe builds DocType permission metadata from `Custom DocPerm` when custom permission rows exist. Importing only an app's permission rows can therefore make the UI use an incomplete matrix: standard rows may remain in `DocPerm`, but roles such as `Accounts Manager` are absent from the metadata consumed by the browser. The backend's `frappe.has_permission` result for the special `Administrator` user is not sufficient to diagnose this UI condition; inspect the effective metadata as well.

## Required implementation

1. Keep app-specific permission definitions in the app's `custom_docperm.json` and role definitions in `role.json`.
2. Do not import `Custom DocPerm` as an ordinary fixture when doing so would replace the effective matrix with only the app's rows.
3. Synchronize permissions additively: include each standard `DocPerm` role/permission-level row unless a deliberate site customization already overrides that exact key, then add the app's own rows.
4. Preserve site-owned `Custom DocPerm` rows. Give generated standard copies a deterministic app-owned prefix so reruns are idempotent and only stale generated rows can be removed.
5. Register the synchronizer after fixtures and after migrations. In Frappe's app installation sequence, `after_install` runs before `sync_fixtures`; `after_sync` runs after fixtures. Do not call a fixture-dependent permission synchronizer from `after_install`.
6. Clear the Frappe cache after changing permissions.

In POS Next, the implementation is `pos_next/permission_sync.py`; `pos_next/hooks.py` registers `pos_next.install.after_sync` and `pos_next.install.after_migrate`. The `after_sync` hook covers fresh installs after `Role` fixtures exist, while `after_migrate` covers upgrades and repeat synchronization.

## Regression and site verification

Run the local regression tests:

```bash
python3 -m unittest pos_next.test_permission_sync
python3 -m py_compile pos_next/permission_sync.py pos_next/install.py pos_next/hooks.py
```

After deploying to a Bench site, run:

```bash
bench --site <site> migrate
```

Then verify that every standard `(DocType, role, permlevel)` row for affected DocTypes appears in effective metadata, app-specific permission rows are present, and no role/permission-level duplicates were introduced. For `Journal Entry`, confirm that metadata includes `Accounts Manager` with `create: 1` and retains the intended `Nexus POS Manager` permission row. Test the **New/Add** button in a logged-in Desk session as a user assigned the relevant standard role; do not rely only on `frappe.has_permission` for `Administrator`.

## Safety rules

- Do not use `bench reset-perms` to fix a problem limited to app-managed DocTypes; it can reset unrelated site customizations globally.
- Do not delete `DocPerm`, `Custom DocPerm`, `Role`, or `Has Role` rows with direct SQL.
- Do not grant `create` to a POS role merely to restore a standard ERPNext button; restore the standard matrix and preserve the intended app-specific role policy.
- Test installation lifecycle in a disposable site if a full fresh-install test is required. Do not uninstall/reinstall a shared site just to validate the hook order.

## Incident record

On 2026-12-02, the `Journal Entry` list showed only the `Nexus POS Manager` permission in browser metadata, with `create: 0`; `Accounts User` and `Accounts Manager` rows existed in standard `DocPerm` but were missing from the effective matrix. The app's isolated `Custom DocPerm` fixture caused the UI discrepancy. Permission synchronization was changed to preserve the standard rows, and the reported screenshot after applying the correction shows the **Agregar Asiento contable** button enabled. The site migration and metadata checks reported no missing standard/app rows or duplicate role-level entries.