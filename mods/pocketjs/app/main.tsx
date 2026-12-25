import { mount } from "@pocketjs/framework/solid";
import App from "./app.tsx";

mount(() => (
  <App hour={12} minute={34} second={56} day={25} month={12} year={2026} gps={0} speed={0} satellites={0} upHours={0} upMinutes={12} upSeconds={34} brightness={80} onBrightness={() => {}} onClose={() => {}} />
));
