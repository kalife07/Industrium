export function PageTitle({ title, intro }: { title: string; intro?: string }) {
  return (
    <div className="flex flex-col gap-2">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {intro && <p className="text-slate-600">{intro}</p>}
    </div>
  );
}
