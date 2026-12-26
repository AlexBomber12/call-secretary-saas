"""Prepare a separate candidate for an existing read-only pilot proxy mount."""
from pathlib import Path
import sys

LEGACY = '        location / { try_files $uri /index.html; }\n'
MARK = '        # Public routes'


def candidate(config: str) -> str:
    template = (Path(__file__).parent / 'runtime/site.cfg').read_text()
    routes = template[template.index(MARK):]
    for guard in ('server_name hellofor.me;', 'return 421;', 'limit_except GET',
                  'location = /api/v1/admin/pilot', 'location /api/v1/ {'):
        if config.count(guard) != 1:
            raise ValueError('Unexpected pilot proxy')
    if config.endswith(routes):
        return config
    tail = LEGACY + '    }\n}\n'
    if not config.endswith(tail) or config.count(LEGACY) != 1:
        raise ValueError('Unexpected fallback')
    return config[:-len(tail)] + routes


if __name__ == '__main__':
    source, output = map(Path, sys.argv[1:])
    rendered = candidate(source.read_text())
    with output.open('x') as out:
        out.write(rendered)
    output.chmod(0o444)