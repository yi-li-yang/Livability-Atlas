import { useId, useMemo, useState } from "react";
import type { Bundle } from "../../data/bundle";
import type { Limit, Profile } from "../../scoring/region";
import { formatMeasured } from "../factors/evidence";
import {
  describeLimit,
  type Limitable,
  limitableIndicators,
  parseNumber,
  rangeOf,
  withLimit,
  withoutLimit,
} from "./limits";

const wholeNumber = new Intl.NumberFormat("en-GB");

/**
 * The hard limits: must-have rules on a measured indicator. A hex cell that fails one, or has no
 * data to check it, is greyed out and not ranked; each limit says how many it could not check. The user adds a rule by choosing an indicator and what it must be: at most or at
 * least a number, or one of a list of categories.
 */
export function LimitsPanel({
  bundle,
  profile,
  unchecked = [],
  onChange,
}: {
  bundle: Bundle;
  profile: Profile;
  /** For each limit of the profile, how many hex cells have no data to check it. */
  unchecked?: readonly number[];
  onChange: (profile: Profile) => void;
}) {
  const choices = useMemo(() => limitableIndicators(bundle), [bundle]);
  const [adding, setAdding] = useState(false);
  const limits = profile.limits ?? [];
  const named = (limit: Limit) =>
    bundle.manifest.indicators.find((i) => i.id === limit.indicator);

  return (
    <section aria-label="Hard limits" className="space-y-2 text-sm">
      <h2 className="group-label">Hard limits</h2>
      <p className="text-xs text-muted">
        Only hex cells known to meet every limit are ranked. The rest are greyed
        out.
      </p>
      {limits.length > 0 && (
        <ul className="space-y-1">
          {limits.map((limit, i) => (
            <li
              key={limit.indicator}
              className="flex items-start justify-between gap-2"
            >
              <span>
                {describeLimit(limit, named(limit))}
                {unchecked[i] > 0 && (
                  <span className="block text-xs text-muted">
                    No data to check: {wholeNumber.format(unchecked[i])} hex{" "}
                    {unchecked[i] === 1 ? "cell" : "cells"}
                  </span>
                )}
              </span>
              <button
                type="button"
                className="shrink-0 underline"
                aria-label={`Remove the limit on ${named(limit)?.name ?? limit.indicator}`}
                onClick={() => onChange(withoutLimit(profile, limit.indicator))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {adding ? (
        <AddLimit
          bundle={bundle}
          choices={choices}
          onAdd={(limit) => {
            onChange(withLimit(profile, limit));
            setAdding(false);
          }}
          onCancel={() => setAdding(false)}
        />
      ) : (
        <button
          type="button"
          className="underline"
          onClick={() => setAdding(true)}
        >
          Add a hard limit
        </button>
      )}
    </section>
  );
}

function AddLimit({
  bundle,
  choices,
  onAdd,
  onCancel,
}: {
  bundle: Bundle;
  choices: Limitable[];
  onAdd: (limit: Limit) => void;
  onCancel: () => void;
}) {
  const field = useId();
  const [id, setId] = useState(choices[0]?.indicator.id ?? "");
  const [kind, setKind] = useState<"max" | "min">("max");
  const [text, setText] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const chosen = choices.find((c) => c.indicator.id === id);
  const range = useMemo(
    () => (chosen ? rangeOf(bundle.columns[chosen.indicator.column]) : null),
    [bundle, chosen],
  );
  if (!chosen) return null;

  const belowZero = (range?.min ?? 0) < 0;
  const number = parseNumber(text, belowZero);
  const unread = text.trim() !== "" && number === null;
  const valid = chosen.kind === "number" ? number !== null : picked.length > 0;
  const unit = chosen.indicator.unit;
  const submit = () => {
    if (!valid) return;
    const indicator = chosen.indicator.id;
    if (chosen.kind === "category") onAdd({ indicator, in: picked });
    else if (number !== null)
      onAdd(
        kind === "max"
          ? { indicator, max: number }
          : { indicator, min: number },
      );
  };

  return (
    <form
      className="space-y-2 border border-rule p-2"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label className="block" htmlFor={`${field}-indicator`}>
        Measure
        <select
          id={`${field}-indicator`}
          className="mt-1 w-full border border-edge p-1"
          value={id}
          onChange={(event) => {
            setId(event.target.value);
            setPicked([]);
            setText("");
          }}
        >
          {choices.map((c) => (
            <option key={c.indicator.id} value={c.indicator.id}>
              {c.indicator.name}
            </option>
          ))}
        </select>
      </label>
      {chosen.kind === "number" ? (
        <>
          <fieldset className="flex gap-3">
            <legend className="sr-only">It must be</legend>
            {(["max", "min"] as const).map((k) => (
              <label key={k} className="flex items-center gap-1">
                <input
                  type="radio"
                  name={`${field}-kind`}
                  checked={kind === k}
                  onChange={() => setKind(k)}
                />
                {k === "max" ? "At most" : "At least"}
              </label>
            ))}
          </fieldset>
          <label className="block" htmlFor={`${field}-number`}>
            Value{unit ? ` (${unit})` : ""}
            <input
              id={`${field}-number`}
              inputMode="decimal"
              className="mt-1 w-full border border-edge p-1"
              value={text}
              aria-invalid={unread}
              aria-describedby={unread ? `${field}-unread` : undefined}
              onChange={(event) => setText(event.target.value)}
            />
          </label>
          {unread && (
            <p
              id={`${field}-unread`}
              role="status"
              className="text-xs font-medium text-ink"
            >
              {!belowZero && parseNumber(text, true) !== null
                ? "This measure is never below 0."
                : "Type one number, such as 1500, 1,500, 1.5k or 7.5."}
            </p>
          )}
          {range && (
            <p className="text-xs text-muted">
              Across the region: {formatMeasured(range.min, chosen.indicator)}{" "}
              to {formatMeasured(range.max, chosen.indicator)}, middle{" "}
              {formatMeasured(range.median, chosen.indicator)}.
            </p>
          )}
        </>
      ) : (
        <fieldset>
          <legend>Only these{unit ? ` (${unit})` : ""}</legend>
          {chosen.values.map((value) => (
            <label key={value} className="mr-3 inline-flex items-center gap-1">
              <input
                type="checkbox"
                checked={picked.includes(value)}
                onChange={(event) =>
                  setPicked(
                    event.target.checked
                      ? [...picked, value]
                      : picked.filter((p) => p !== value),
                  )
                }
              />
              {value}
            </label>
          ))}
        </fieldset>
      )}
      <div className="flex gap-3">
        <button type="submit" className="underline" disabled={!valid}>
          Add limit
        </button>
        <button type="button" className="underline" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
