import { Link } from "@/i18n/navigation";

type Choice = { value: string; label: string; query: Record<string, string> };

/** A choice kept in the address, so it survives a reload and works without JavaScript. */
export function ChoiceLinks({
  label,
  pathname,
  current,
  choices,
}: {
  label: string;
  pathname: string;
  current: string;
  choices: Choice[];
}) {
  return (
    <nav aria-label={label} className="flex flex-wrap gap-2">
      {choices.map(({ value, label: text, query }) => (
        <Link
          key={value}
          href={{ pathname, query }}
          scroll={false}
          aria-current={value === current ? "true" : undefined}
          className="inline-flex min-h-10 items-center rounded-full border border-slate-300 bg-white px-4 text-sm hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-blue-700 aria-[current]:border-blue-700 aria-[current]:bg-blue-50 aria-[current]:font-semibold aria-[current]:text-blue-900"
        >
          {text}
        </Link>
      ))}
    </nav>
  );
}
