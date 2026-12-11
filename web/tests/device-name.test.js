import { defaultDeviceName } from '../app/core/device-name.js';
import { assert, assertEquals } from './helpers.js';

const UA = {
  iphoneSafari:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.6.3 Mobile/15E148 Safari/604.1',
  iphoneChrome:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/120.0.6099.119 Mobile/15E148 Safari/604.1',
  iphoneFirefox:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/121.0 Mobile/15E148 Safari/605.1.15',
  androidChrome:
    'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36',
  androidTablet:
    'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36',
  samsung:
    'Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/24.0 Chrome/117.0.0.0 Mobile Safari/537.36',
  macSafari:
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15',
  windowsEdge:
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
  linuxFirefox: 'Mozilla/5.0 (X11; Linux x86_64; rv:121.0) Gecko/20100101 Firefox/121.0',
};

Deno.test('names the device and the browser', () => {
  assertEquals(defaultDeviceName(UA.iphoneSafari), 'iPhone · Safari');
  assertEquals(defaultDeviceName(UA.iphoneChrome), 'iPhone · Chrome');
  assertEquals(defaultDeviceName(UA.iphoneFirefox), 'iPhone · Firefox');
  assertEquals(defaultDeviceName(UA.androidChrome), 'Android phone · Chrome');
  assertEquals(defaultDeviceName(UA.androidTablet), 'Android tablet · Chrome');
  assertEquals(defaultDeviceName(UA.samsung), 'Android phone · Samsung Internet');
  assertEquals(defaultDeviceName(UA.windowsEdge), 'Windows PC · Edge');
  assertEquals(defaultDeviceName(UA.linuxFirefox), 'Linux PC · Firefox');
});

Deno.test('an iPad that presents itself as a Mac is told apart by its touch points', () => {
  assertEquals(defaultDeviceName(UA.macSafari, 5), 'iPad · Safari');
  assertEquals(defaultDeviceName(UA.macSafari, 0), 'Mac · Safari');
});

Deno.test('unknown agents still get a usable name within the hub limit', () => {
  assertEquals(defaultDeviceName(''), 'Device · Browser');
  assert(defaultDeviceName('x'.repeat(500)).length <= 64);
});
