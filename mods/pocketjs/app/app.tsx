import { Text, View } from "@pocketjs/framework/solid/components";
import type { i32 } from "@pocketjs/framework/solid/std";
import { gpsText, step, tap, taps, two } from "./app";

/** The host fills the props in before each frame and carries out the two events (../src/lib.rs).
 * It looks for a node whose debugName ends in "Button" under the finger. */
export default function App(props: {
  hour: i32;
  minute: i32;
  second: i32;
  day: i32;
  month: i32;
  year: i32;
  gps: i32;
  speed: i32;
  satellites: i32;
  upHours: i32;
  upMinutes: i32;
  upSeconds: i32;
  brightness: i32;
  onBrightness: (percent: i32) => void;
  onClose: () => void;
}) {
  return (
    <View debugName="Dashboard" class="w-full h-full bg-slate-950">
      <Text class="absolute left-[14] top-[8] text-4xl font-bold text-white">{two(props.hour)}:{two(props.minute)}:{two(props.second)}</Text>
      <Text class="absolute left-[16] top-[54] text-sm text-slate-400">{props.day}.{props.month}.{props.year}</Text>
      <View debugName="CloseButton" class="absolute right-[8] top-[8] w-[72] h-[40] items-center justify-center rounded-lg bg-red-600 active:bg-red-700" focusable onPress={() => props.onClose()}>
        <Text class="text-sm font-bold text-white">Close</Text>
      </View>

      <View class="absolute left-[8] top-[82] w-[148] h-[62] flex-col justify-center px-3 rounded-lg bg-slate-800">
        <Text class="text-xs text-slate-400">GPS, {props.satellites} satellites</Text>
        <Text class={props.gps >= 3 ? "text-lg font-bold text-emerald-500" : "text-lg font-bold text-amber-500"}>{gpsText(props.gps, props.speed)}</Text>
      </View>
      <View debugName="TapButton" class="absolute left-[164] top-[82] w-[148] h-[62] flex-col justify-center px-3 rounded-lg bg-slate-800 active:bg-slate-700" focusable onPress={tap}>
        <Text class="text-xs text-slate-400">Running, {taps()} taps</Text>
        <Text class="text-lg font-bold text-white">{props.upHours}:{two(props.upMinutes)}:{two(props.upSeconds)}</Text>
      </View>

      <View class="absolute left-[8] top-[152] w-[304] h-[80] rounded-lg bg-slate-800">
        <Text class="absolute left-[92] top-[14] text-xs text-slate-400">Brightness {props.brightness}%</Text>
        <View class="absolute left-[92] top-[42] w-[120] h-[10] rounded-[5] bg-slate-700" />
        <View class="absolute left-[92] top-[42] h-[10] rounded-[5] bg-gradient-to-r from-blue-500 to-cyan-500" style={{ width: props.brightness + 20 }} />
        <View debugName="DarkerButton" class="absolute left-[10] top-[10] w-[68] h-[60] items-center justify-center rounded-lg bg-blue-600 active:bg-blue-700" focusable onPress={() => props.onBrightness(step(props.brightness, -10))}>
          <Text class="text-2xl font-bold text-white">-</Text>
        </View>
        <View debugName="BrighterButton" class="absolute right-[10] top-[10] w-[68] h-[60] items-center justify-center rounded-lg bg-blue-600 active:bg-blue-700" focusable onPress={() => props.onBrightness(step(props.brightness, 10))}>
          <Text class="text-2xl font-bold text-white">+</Text>
        </View>
      </View>
    </View>
  );
}
