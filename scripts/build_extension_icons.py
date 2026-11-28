import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description='Render bundled RoleAtlas compass icons without network requests')
    parser.add_argument('--executable')
    args = parser.parse_args()
    folder = BASE / 'extension/icons'
    source = (folder / 'compass.svg').read_text()
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True, **({'executable_path': args.executable} if args.executable else {}))
        page = browser.new_page(viewport={'width': 128, 'height': 128}, device_scale_factor=1)
        page.route('**/*', lambda route: route.abort())
        for size in (16, 32, 48, 128):
            page.set_content('<style>html,body{margin:0;background:transparent}svg{display:block;width:' + str(size) + 'px;height:' + str(size) + 'px}</style>' + source)
            page.locator('svg').screenshot(path=str(folder / f'icon-{size}.png'), omit_background=True)
        browser.close()
    print('Generated 16/32/48/128px extension compass icons')


if __name__ == '__main__':
    main()
