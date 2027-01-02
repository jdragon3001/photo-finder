// The landing page from top to bottom, on a laptop and a phone, and its button opens the finder.
export const state = 'landing';
export default async (page, story) => {
  for (const id of ['how', 'evaluation', 'results', 'limits']) {
    await page.locator('#' + id).scrollIntoViewIfNeeded();
    await story(page, { title: `Section ${id}`, you: `scroll to ${id}`, see: 'the section reads well' });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => scrollTo(0, 0));
  await story(page, { title: 'Phone, top', you: 'open the page on a phone', see: 'title, buttons and example photos fit' });
  await page.locator('#results').scrollIntoViewIfNeeded();
  await story(page, { title: 'Phone, testing', you: 'scroll to the testing section', see: 'figures and bars fit' });
  await page.setViewportSize({ width: 1000, height: 600 });
  await page.locator('.hero a.btn.p').click();
  await page.waitForURL(/app\.html/);
  await story(page, { title: 'Open the finder', you: 'press Open the finder', see: 'the finder opens' });
};
