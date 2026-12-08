const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const context = {window: {}, Intl};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../../static/js/olimlar-numbers.js'), 'utf8'), context);
const format = context.window.olimlarFormatNumber;

test('display thousands with spaces, including four-digit and negative counts', () => {
  assert.equal(format(0), '0');
  assert.equal(format(1000), '1 000');
  assert.equal(format(12345), '12 345');
  assert.equal(format(-1234567), '-1 234 567');
});

test('keep the locale decimal separator when replacing thousands separators', () => {
  const parts = new Intl.NumberFormat('uz-UZ').formatToParts(1.5);
  const decimal = parts.find(part => part.type === 'decimal').value;
  assert.equal(format(12345.5), '12 345' + decimal + '5');
});
