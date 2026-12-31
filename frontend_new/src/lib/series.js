/**
 * Prepare stored readings for a chart: average them into at most `limit` points,
 * and split them where JOC was not running so no line is drawn across the gap.
 */
export function toSegments(points, limit = 240) {
  if (!points.length) return [];
  const sorted = [...points].sort((a, b) => a.at - b.at);
  const steps = sorted.slice(1).map((point, index) => point.at - sorted[index].at).sort((a, b) => a - b);
  const usualStep = steps[Math.floor(steps.length / 2)] || 60;

  // Readings are minutes apart in the past and seconds apart just now.
  const gap = Math.max(usualStep * 3, 180);
  const runs = [[sorted[0]]];
  for (let index = 1; index < sorted.length; index += 1) {
    if (sorted[index].at - sorted[index - 1].at > gap) runs.push([]);
    runs.at(-1).push(sorted[index]);
  }

  const size = Math.ceil(sorted.length / limit);
  return runs.map((run) => {
    const averaged = [];
    for (let index = 0; index < run.length; index += size) {
      const chunk = run.slice(index, index + size);
      const mean = (key) => chunk.reduce((sum, point) => sum + point[key], 0) / chunk.length;
      averaged.push({ at: mean('at'), cpu: mean('cpu'), memory: mean('memory') });
    }
    return averaged;
  });
}

/** Round clock times inside the range, at most `count` of them. */
export function timeTicks(from, to, count = 6) {
  const minutes = [5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440, 2880];
  const span = (to - from) / 60;
  const step = (minutes.find((value) => span / value <= count) || 2880) * 60;
  const offset = new Date(from * 1000).getTimezoneOffset() * 60;
  const ticks = [];
  for (let at = Math.ceil((from - offset) / step) * step + offset; at < to; at += step) ticks.push(at);
  return ticks;
}
