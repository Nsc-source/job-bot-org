from setuptools import setup, find_packages

setup(
    name="job-bot",
    version="1.0.0",
    packages=find_packages(),
    install_requires=open("requirements.txt").read().splitlines(),
    entry_points={"console_scripts": ["job-bot=main:app"]},
    python_requires=">=3.10",
)
