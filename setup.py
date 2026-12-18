from setuptools import setup, find_packages

setup(
    name="oz-tracker",
    version="0.2.1",
    packages=find_packages(exclude=["tests", "tests.*"]),
    install_requires=[
        "pandas>=1.4.0",
        "numpy>=1.21.0",
        "requests>=2.27.0",
        "openpyxl>=3.0.0",
        "python-dateutil>=2.8.1",
    ],
)
