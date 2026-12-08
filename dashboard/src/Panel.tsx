import { useId, type ReactNode } from "react";

export function Panel({
  title,
  children,
}: Readonly<{ title: string; children: ReactNode }>) {
  const heading = useId();
  return (
    <section className="panel" aria-labelledby={heading}>
      <h2 id={heading}>{title}</h2>
      {children}
    </section>
  );
}
