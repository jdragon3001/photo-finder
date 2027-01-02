// The evaluation section on a laptop and a phone.
export const state = 'landing';
export default async (page, story) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.locator('#evaluation').scrollIntoViewIfNeeded();
  await page.evaluate(() => document.getElementById('evaluation').scrollIntoView());
  await story(page, { title: 'Evaluation, laptop', you: 'scroll to the evaluation', see: 'three clear parts' });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => document.getElementById('evaluation').scrollIntoView());
  await story(page, { title: 'Evaluation, phone', you: 'open it on a phone', see: 'it stacks cleanly' });
};
