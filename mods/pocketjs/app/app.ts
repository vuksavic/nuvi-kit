import { createSignal } from "solid-js";
import type { i32 } from "@pocketjs/framework/solid/std";

export const [taps, setTaps] = createSignal<i32>(0);

export function tap(): void {
  setTaps(taps() + 1);
}

/** One step of 10 percent. Below 10 the screen gets too dark to find the button again. */
export function step(percent: i32, by: i32): i32 {
  const next: i32 = percent + by;
  return next < 10 ? 10 : next > 100 ? 100 : next;
}

export function two(n: i32): string {
  return n < 10 ? `0${n}` : `${n}`;
}

/** The state that the firmware keeps for the GPS: 3 and higher have a position. */
export function gpsText(state: i32, speed: i32): string {
  return state >= 3 ? `${speed} km/h` : "Searching";
}
