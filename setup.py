from setuptools import find_packages, setup

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="wormcli",
    version="1.0.0",
    author="WormTeam",
    author_email="worm@example.com",
    description="Умный CLI-ассистент: исправляет команды, отвечает на вопросы, интегрируется в shell",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/wormteam/wormcli",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=[
        # Нет обязательных зависимостей — только stdlib
        # Ollama: опционально, через urllib
    ],
    extras_require={
        "dev": [
            "pytest>=7.0",
            "pytest-cov>=4.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "wormcli=wormcli.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Environment :: Console",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: MIT License",
        "Operating System :: POSIX :: Linux",
        "Operating System :: MacOS",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: System :: Systems Administration",
        "Topic :: Utilities",
    ],
    keywords="cli terminal command correction shell helper",
    project_urls={
        "Bug Tracker": "https://github.com/wormteam/wormcli/issues",
        "Documentation": "https://github.com/wormteam/wormcli#readme",
    },
)
