# Publishing the PyRadGUI Web source repository

The original desktop repository remains at https://github.com/Bionic-TMH/PyRadGUI. Keep the modernization as a separate repository to avoid overwriting the original application history.

Suggested new repository name: `PyRadGUI-Web`.

After creating an empty repository in the authorized GitHub account/organization, run from this project root:

```bash
git init
git add .
git commit -m "Prepare PyRadGUI Web 2.0.0a2 alpha"
git branch -M main
git remote add origin https://github.com/OWNER/PyRadGUI-Web.git
git push -u origin main
```

Replace `OWNER` with the GitHub account or organization. Do not add patient data, local virtual environments, extracted imaging, credentials, or model outputs to Git. Check organizational ownership and contributor authorization before publishing.

For the next release, configure the PyPI Trusted Publisher described in `PUBLISH_TO_PYPI.md`.
