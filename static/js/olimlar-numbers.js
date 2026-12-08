/* Format visible quantities independently of the browser's default grouping. */
(function () {
  'use strict';

  var formatter = new Intl.NumberFormat('uz-UZ', { useGrouping: true });
  window.olimlarFormatNumber = function (value) {
    return formatter.formatToParts(value).map(function (part) {
      return part.type === 'group' ? ' ' : part.value;
    }).join('');
  };
})();
