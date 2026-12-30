import { classNames } from "../../utils";

interface CardProps {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  /** Keeps the subtitle under the title when the actions are more than one line high. */
  subtitleBeside?: boolean;
  className?: string;
  bodyClassName?: string;
  children: React.ReactNode;
}

export function Card({ title, subtitle, actions, subtitleBeside, className, bodyClassName, children }: CardProps) {
  const below = subtitle && <p className="text-sm text-gray-500 mt-0.5">{subtitle}</p>;
  return (
    <section className={classNames("bg-white rounded-lg shadow-sm border border-gray-200", className)}>
      {(title || actions) && (
        <header className="px-5 py-4 border-b border-gray-200">
          <div className={classNames("flex justify-between gap-4", subtitleBeside ? "items-start" : "items-center")}>
            <div className="min-w-0">
              {title && <h2 className="text-base font-semibold text-gray-900">{title}</h2>}
              {subtitleBeside && below}
            </div>
            {actions && <div className="flex flex-shrink-0 items-center gap-2">{actions}</div>}
          </div>
          {!subtitleBeside && below}
        </header>
      )}
      <div className={classNames("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}
