import { useId, useState, type KeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";

import { classNames } from "../../utils";
import { isSymbolShaped, parseSymbolList, searchSymbols, toSymbol } from "../../utils/symbolSearch";

interface Props {
  label: string;
  placeholder: string;
  wrapperClassName?: string;
  iconClassName?: string;
  inputClassName?: string;
  autoFocus?: boolean;
}

/** The list is a separate chunk, downloaded the first time a search box gets focus. */
const loadSymbols = () =>
  import("../../assets/symbols.txt?raw").then((m) => parseSymbolList(m.default));

/** Typeahead that opens `/analyze/:symbol` on a chosen suggestion or Enter. */
export function TickerSearch({
  label,
  placeholder,
  wrapperClassName,
  iconClassName,
  inputClassName,
  autoFocus,
}: Props) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [wanted, setWanted] = useState(!!autoFocus);
  const navigate = useNavigate();
  const listId = useId();

  const list = useQuery({
    queryKey: ["symbol-list"],
    queryFn: loadSymbols,
    enabled: wanted,
    staleTime: Infinity,
    gcTime: Infinity,
  });

  const matches = searchSymbols(list.data ?? [], text);
  const typed = toSymbol(text);
  // Offer the typed text itself when it could be a ticker the list does not have.
  const offerTyped = isSymbolShaped(text) && !matches.some((m) => m.symbol === typed);
  const options = [...matches.map((m) => m.symbol), ...(offerTyped ? [typed] : [])];
  const isOpen = open && text.trim() !== "" && options.length > 0;
  const current = Math.min(active, options.length - 1);

  const choose = (symbol: string) => {
    setText("");
    setOpen(false);
    navigate(`/analyze/${symbol}`);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
      const step = e.key === "ArrowDown" ? 1 : -1;
      if (options.length) setActive((current + step + options.length) % options.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (isOpen) choose(options[current]);
      else if (isSymbolShaped(text)) choose(typed);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const optionClass = (index: number) =>
    classNames("flex cursor-pointer gap-3 px-3 py-2 text-left", index === current && "bg-blue-50");

  return (
    <div className={classNames("relative", wrapperClassName)}>
      {iconClassName && <Search className={iconClassName} />}
      <input
        type="text"
        role="combobox"
        aria-label={label}
        aria-expanded={isOpen}
        aria-controls={listId}
        aria-activedescendant={isOpen ? `${listId}-${current}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        autoFocus={autoFocus}
        placeholder={placeholder}
        className={inputClassName}
        value={text}
        onFocus={() => {
          setWanted(true);
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
        onChange={(e) => {
          setText(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onKeyDown={onKeyDown}
      />
      {isOpen && (
        <ul
          id={listId}
          role="listbox"
          className="absolute right-0 top-full z-50 mt-1 w-80 max-w-[90vw] overflow-hidden rounded-lg border border-slate-300 bg-white text-sm text-slate-900 shadow-lg"
        >
          {options.map((symbol, index) => {
            const match = matches[index];
            return (
              <li
                key={match ? symbol : "typed"}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === current}
                className={classNames(optionClass(index), !match && "border-t border-slate-200")}
                // Keep focus on the input, so blur does not close the list before the click.
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(index)}
                onClick={() => choose(symbol)}
              >
                {match ? (
                  <>
                    <strong className="w-16 shrink-0">{match.symbol}</strong>
                    <span className="truncate text-slate-600">{match.name}</span>
                  </>
                ) : (
                  <span className="text-xs text-slate-600">Analyze "{symbol}"</span>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
