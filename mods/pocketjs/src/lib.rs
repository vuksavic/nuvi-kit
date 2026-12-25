//! The dashboard app for the nüvi 250. host.c calls dash_start once and dash_frame about 30 times a second.
//! It draws with PocketJS's software renderer straight into the screen buffer, without PocketJS's runtime layer.
#![no_std]
#![allow(static_mut_refs)] // one task, no interrupt handler calls this

extern crate alloc;

use alloc::vec::Vec;
use core::alloc::{GlobalAlloc, Layout};
use core::cell::UnsafeCell;
use linked_list_allocator::Heap;
use microts::{Input, NodeId, Ui};
use pocket_render::damage::{DamageTarget, DamageTracker};

include!(concat!(env!("NUVI_GENERATED"), "/include.rs"));
use generated::{AppApp, AppEvent, AppModel, AppProps, AppViewModel};

const WIDTH: usize = 320;
const HEIGHT: usize = 240;

/// What host.c knows, in the same order there.
#[repr(C)]
#[derive(Clone, Copy, PartialEq)]
pub struct Device {
    clock: [i32; 6], // hour, minute, second, day, month, year
    gps: i32,
    speed: i32, // km/h
    satellites: i32,
    up: i32, // seconds
    brightness: i32,
    touch: [i32; 3], // finger down, x, y
}

/// What the app wants from host.c.
#[repr(C)]
pub struct Wish {
    show: i32, // the picture changed
    close: i32,
    brightness: i32, // 0: leave it
    taps: i32,
}

struct Dashboard {
    app: AppApp<AppModel>,
    held: NodeId, // the button that the finger went down on
    down: bool,
    device: Option<Device>, // of the last frame
    still: u32,             // frames without a change in the picture
    shown: Vec<u32>,        // the drawing commands of the picture on the screen
    buffers: [(*mut u16, DamageTracker); 2], // the screen has two, and each keeps the picture before the last
}

impl Dashboard {
    /// Draws what differs from the picture that this buffer still holds.
    fn draw(&mut self, screen: &mut [u16]) {
        let at = screen.as_mut_ptr();
        let slot = self.buffers.iter().position(|b| b.0 == at || b.0.is_null()).unwrap_or(0);
        if self.buffers[slot].0 != at {
            self.buffers[slot] = (at, DamageTracker::new());
        }
        let tracker = &mut self.buffers[slot].1;
        let core = self.app.ui_mut().core_mut();
        let target = DamageTarget::new(WIDTH as u32, HEIGHT as u32, 1, 0);
        let plan = tracker.prepare(&*core, &self.shown, target).unwrap();
        pocket_raster::render_scaled_rgb565_regions(&*core, &self.shown, screen, 1, plan.regions());
        tracker.commit(&*core, &self.shown, target);
    }
}

fn props(d: &Device) -> AppProps {
    let [hour, minute, second, day, month, year] = d.clock;
    AppProps {
        hour, minute, second, day, month, year,
        gps: d.gps,
        speed: d.speed,
        satellites: d.satellites,
        upHours: d.up / 3600,
        upMinutes: d.up / 60 % 60,
        upSeconds: d.up % 60,
        brightness: d.brightness,
    }
}

/// The node under a point, or the closest node around it, whose debugName ends in "Button".
fn button_at(ui: &mut Ui, x: i32, y: i32) -> NodeId {
    let mut id = ui.core_mut().hit_test(x as f32, y as f32);
    while id > 0 {
        if ui.debug_name(NodeId(id)).is_some_and(|name| name.ends_with("Button")) {
            return NodeId(id);
        }
        id = ui.core().node_parent(id);
    }
    NodeId::NONE
}

impl Dashboard {
    fn new(device: &Device) -> Self {
        let mut ui = Ui::new();
        assert!(ui.load_styles(include_bytes!(concat!(env!("NUVI_GENERATED"), "/styles.bin"))));
        ui.core_mut().set_viewport(WIDTH as f32, HEIGHT as f32);
        load_fonts(&mut ui);
        load_images(&mut ui);
        Self { app: AppApp::new(ui, props(device), AppModel::default()), held: NodeId::NONE, down: false, device: None, still: 0, shown: Vec::new(), buffers: [(core::ptr::null_mut(), DamageTracker::new()), (core::ptr::null_mut(), DamageTracker::new())] }
    }

    fn frame(&mut self, device: &Device, screen: &mut [u16]) -> Wish {
        let mut wish = Wish { show: 0, close: 0, brightness: 0, taps: self.app.model.taps() };
        // An app with timers (await frames) has to run every frame. This one moves only while a transition runs.
        if self.device == Some(*device) && self.still > 2 {
            return wish;
        }
        self.device = Some(*device);
        let [down, x, y] = device.touch;
        let under = if down != 0 || self.down { button_at(self.app.ui_mut(), x, y) } else { NodeId::NONE };
        let mut input = Input::default();
        if down != 0 && !self.down {
            self.held = under;
        } else if down == 0 && self.down {
            if under == self.held && under != NodeId::NONE {
                input = Input::press(under); // a tap counts when the finger leaves the button it went down on
            }
            self.app.ui_mut().core_mut().set_active(self.held.0, false);
            self.held = NodeId::NONE;
        }
        self.down = down != 0;
        if self.held != NodeId::NONE {
            self.app.ui_mut().core_mut().set_active(self.held.0, under == self.held);
        }

        self.app.set_props(props(device));
        for event in self.app.frame(&input) {
            match event {
                AppEvent::Brightness(percent) => wish.brightness = *percent,
                AppEvent::Close => wish.close = 1,
            }
        }
        wish.taps = self.app.model.taps();
        let ui = self.app.ui_mut();
        for _ in 0..TICK_HZ / 30 {
            ui.tick();
        }
        let words = &ui.core_mut().draw().words;
        self.still += 1;
        if *words != self.shown {
            self.shown.clone_from(words);
            self.draw(screen);
            self.still = 0;
            wish.show = 1;
        }
        wish
    }
}

extern "C" {
    /// Leaves the program. host.c returns the number to the PC.
    fn dash_fail(line: u32) -> !;
}

static mut DASHBOARD: Option<Dashboard> = None;

/// # Safety
/// The heap must be free memory, and every call must come from the same task.
#[no_mangle]
pub unsafe extern "C" fn dash_start(heap: *mut u8, length: usize, device: &Device) {
    (*ALLOCATOR.0.get()).init(heap, length);
    DASHBOARD = Some(Dashboard::new(device));
}

/// # Safety
/// After dash_start. `screen` has 320x240 pixels.
#[no_mangle]
pub unsafe extern "C" fn dash_frame(device: &Device, screen: *mut u16, wish: &mut Wish) {
    let screen = core::slice::from_raw_parts_mut(screen, WIDTH * HEIGHT);
    *wish = DASHBOARD.as_mut().unwrap().frame(device, screen);
}

struct Allocator(UnsafeCell<Heap>);
unsafe impl Sync for Allocator {}
unsafe impl GlobalAlloc for Allocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        (*self.0.get()).allocate_first_fit(layout).map_or(core::ptr::null_mut(), |p| p.as_ptr())
    }
    unsafe fn dealloc(&self, p: *mut u8, layout: Layout) {
        (*self.0.get()).deallocate(core::ptr::NonNull::new_unchecked(p), layout);
    }
}
#[global_allocator]
static ALLOCATOR: Allocator = Allocator(UnsafeCell::new(Heap::empty()));

struct OneTask;
critical_section::set_impl!(OneTask);
unsafe impl critical_section::Impl for OneTask {
    unsafe fn acquire() -> bool {
        false
    }
    unsafe fn release(_: bool) {}
}

#[panic_handler]
fn panic(info: &core::panic::PanicInfo) -> ! {
    unsafe { dash_fail(info.location().map_or(0, |place| place.line())) }
}
