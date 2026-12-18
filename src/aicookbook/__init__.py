"""aicookbook: a Python SDK for agentic AI apps on Azure.

This file marks the folder as a Python package, so that "import aicookbook" works.

It is empty on purpose. Apps import each module directly, for example:

    from aicookbook.azure import models

We do not import the modules here. If we did, "import aicookbook" would also try
to import modules that need extras (for example agents), and that fails when the
app did not install those extras.

To see which version of aicookbook is installed, use:

    from importlib.metadata import version
    version("aicookbook")

The version number is kept in one place only: pyproject.toml.
"""
