// The how-it-works panels on a laptop.
export const state = 'landing';
export default async (page, story) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.evaluate(() => document.getElementById('how').scrollIntoView());
  await story(page, { title: 'How it works, laptop', you: 'scroll to how it works', see: 'four panels with technical headings' });
};
