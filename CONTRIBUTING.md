# Contributing

Run the test suite from the repository root with Python 3.11 or newer.

```sh
python -B -m unittest discover -s tests -v
```

Use fictional campaign data for bug reports. Include the manifest, a minimal CSV, the command, and the expected and actual output. Keep account identifiers, credentials, and customer data out of shared fixtures.

When changing report output, run `python -B -m paid_media_reporting --output output/refreshed-example`, then replace the four files in `examples/` with the generated versions. The test suite checks those files byte for byte. Update the [field dictionary](docs/data-dictionary.md) when changing an input or a calculation.
