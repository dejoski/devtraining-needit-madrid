# NeedIt pre-import checks

This is a **tools-only branch**. Keep it separate from ServiceNow. Never merge the tools into an import branch. Use two checkouts, one containing this validator and one containing the original export.

Run with Python 3.10 or newer from the tools checkout.

```sh
python tools/test_check_export.py
python tools/check_export.py ../export
python tools/check_export.py ../export --baseline
```

The first command tests temporary copies. The second checks the structure and ownership of this app's XML files. The third also compares the working files byte for byte to the original Git revision. Supply a trusted full commit ID after `--baseline` to compare to another known revision in the export clone. Git must have that revision available. Checkout line-ending conversion also changes bytes.

A zero exit means the requested checks passed. Exit 1 identifies differences for review. Exit 2 indicates a check could not be completed. This tool neither regenerates nor interprets the vendor checksum. Only ServiceNow can confirm importability. If differences are unexpected, retain both revisions and inspect their history before choosing a trusted complete export.
