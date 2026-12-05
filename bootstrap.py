"""Initialize private configuration without overwriting any existing file."""
import os
import secrets
from pathlib import Path
from config.environment import APP_DATA_DIR

def main():
    # Importing settings before the secret exists is intentionally avoided.
    data = APP_DATA_DIR
    data.mkdir(exist_ok=True)
    env_file = data / '.env'
    if env_file.exists():
        print('Private .env already exists; preserved.')
        return
    template = Path(__file__).with_name('.env.example').read_text(encoding='utf-8')
    template = template.replace('APP_DATA_DIR=D:/LAN-Messenger-Data', f'APP_DATA_DIR={data.as_posix()}')
    template = template.replace('REPLACE_WITH_A_LONG_RANDOM_SECRET', secrets.token_urlsafe(64))
    # Default stays loopback. LAN listen address must be an explicit configuration choice.
    with env_file.open('x', encoding='utf-8') as stream:
        stream.write(template)
    print(f'Created private configuration: {env_file}')

if __name__ == '__main__':
    main()
