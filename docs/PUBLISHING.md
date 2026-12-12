# Publishing checklist

The repository is [jul-fls/go2rtc_monitor](https://github.com/jul-fls/go2rtc_monitor).
The `origin` remote and manifest documentation, issue tracker and `@jul-fls` code
owner are configured. Configuring the remote does not upload the local source.

Use the local helper with real values:

```sh
python scripts/prepare_release.py --repository jul-fls/go2rtc_monitor --codeowner jul-fls
```

This updates the manifest documentation, issue tracker and code owner. It does not
create a repository, upload files, tag a release or publish anything. Review the
diff before committing.

1. Set the real repository metadata, enable private vulnerability reporting and
   review the MIT attribution.
2. Run pure and actual HA tests, Ruff, Hassfest and HACS validation on GitHub.
   Existing workflows run these but their presence is not evidence that they passed.
3. Test on a real HA instance, including source-device ownership and uninstall.
4. Add the integration logo/branding according to current Marketplace requirements.
   The custom-repository HACS check currently ignores `brands` only.
5. Create a version tag matching `manifest.json`, release notes and a release.
6. Test installation through HACS as a custom repository, then follow the
   [current HACS / Marketplace submission process](https://www.hacs.xyz/docs/publish/start/).

The project is not pre-approved or listed in the default catalog. Acceptance is an
external review and cannot be asserted by this implementation.
