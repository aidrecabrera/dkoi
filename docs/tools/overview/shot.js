// Screenshot the overview page in one theme: node shot.js PAGE.html OUT.png light|dark
const {chromium} = require('playwright');
(async () => {
  const [src, out, theme] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage({viewport: {width: 1400, height: 1200}, deviceScaleFactor: 2});
  await p.goto('file://' + src);
  await p.evaluate(t => { document.documentElement.dataset.theme = t; }, theme);
  await p.waitForSelector('body[data-ready]');
  await p.locator('body').screenshot({path: out, omitBackground: true});
  await b.close();
})();
