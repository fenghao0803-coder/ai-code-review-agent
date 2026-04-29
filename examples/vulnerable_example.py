import subprocess

import requests

API_KEY = "sk-exampleNotARealSecretButLongEnoughForScanner123"


def run_user_command(command: str) -> str:
    return subprocess.check_output(command, shell=True, text=True)


def fetch(url: str) -> str:
    return requests.get(url, verify=False).text
