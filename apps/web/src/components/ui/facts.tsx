/** Names and values. What isn't filled in is left out. */
export function Facts({
  facts,
  empty,
}: {
  facts: [label: string, value: string | null | undefined][];
  empty?: string;
}) {
  const known = facts.filter(([, value]) => value);
  if (known.length === 0) return empty ? <p className="text-slate-600">{empty}</p> : null;
  return (
    <dl className="flex flex-col gap-2">
      {known.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-4">
          <dt className="text-slate-600">{label}</dt>
          <dd className="min-w-0 text-end font-medium wrap-anywhere">
            <bdi>{value}</bdi>
          </dd>
        </div>
      ))}
    </dl>
  );
}
