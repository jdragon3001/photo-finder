// The test card on a laptop and a phone.
export const state = 'landing';
export default async (page, story) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.evaluate(() => document.querySelector('.evc.test').scrollIntoView());
  await story(page, { title: 'Test card, laptop', you: 'scroll to the test', see: 'three ways with their scores' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => document.querySelector('.shapes').scrollIntoView());
  await story(page, { title: 'Test card, phone', you: 'open it on a phone', see: 'the three stack' });
};
