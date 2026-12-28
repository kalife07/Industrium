/** A round number at or above the highest bar, so the axis reads 0, 5K, 10K. */
export function axisMaximum(highest: number): number {
  if (highest <= 0) return 0;
  const power = 10 ** Math.floor(Math.log10(highest));
  const step = [1, 2, 4, 5, 10].find((candidate) => candidate * power >= highest) ?? 10;
  return step * power;
}
