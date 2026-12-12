import { useState } from "react";

import toast from "react-hot-toast";

import { useAddSymbol, useCreateWatchlist, useWatchlists } from "../../hooks/queries";
import { Button, Select } from "../ui";

export function AddToWatchlist({ symbol }: { symbol: string }) {
  const lists = useWatchlists();
  const add = useAddSymbol();
  const create = useCreateWatchlist();
  const [chosen, setChosen] = useState("");

  const all = lists.data ?? [];
  const target = all.find((w) => w.id === chosen) ?? all[0];
  const saved = !!target?.symbols.includes(symbol);

  const onAdd = () => {
    const done = { onSuccess: () => toast.success(`${symbol} added to your watchlist`) };
    if (target) add.mutate({ id: target.id, symbol }, done);
    else create.mutate({ name: "My Watchlist", symbols: [symbol] }, done);
  };

  return (
    <div className="flex items-center gap-2">
      {all.length > 1 && (
        <Select aria-label="Watchlist" value={target?.id ?? ""} onChange={(e) => setChosen(e.target.value)}>
          {all.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </Select>
      )}
      <Button
        variant="secondary"
        onClick={onAdd}
        disabled={!lists.data || saved || add.isPending || create.isPending}
      >
        {saved ? "In watchlist" : "Add to Watchlist"}
      </Button>
    </div>
  );
}
