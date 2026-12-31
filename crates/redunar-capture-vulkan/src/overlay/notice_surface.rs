//! One persistently mapped RGBA buffer per queue, with disjoint slots for
//! in-flight frames. Coherent memory avoids staging submissions or queue waits.
use super::{DeviceFunctions, MAX_QUEUE_CONTEXTS, RenderTarget};
#[allow(clippy::wildcard_imports)]
use crate::ffi::*;
use redunar_capture::{ReplayMenuTelemetry, menu, notice};
use std::{
    ffi::c_void,
    ptr::{null, null_mut},
};

const STORAGE_BUFFER: i32 = 7;
const MENU_SLOTS: usize = 3;
const MENU_OFFSET: usize = notice::BYTES * MAX_QUEUE_CONTEXTS;
const SIZE: u64 = (MENU_OFFSET + menu::BYTES * MENU_SLOTS) as u64;
type VkDescriptorSet = u64;
type VkDescriptorPool = u64;
type VkDescriptorSetLayout = u64;
#[repr(C)]
struct VkDescriptorSetLayoutBinding {
    binding: u32,
    descriptor_type: i32,
    descriptor_count: u32,
    stage_flags: u32,
    immutable_samplers: *const u64,
}

#[repr(C)]
struct VkDescriptorSetLayoutCreateInfo {
    s_type: i32,
    p_next: *const c_void,
    flags: u32,
    binding_count: u32,
    bindings: *const VkDescriptorSetLayoutBinding,
}

#[repr(C)]
struct VkDescriptorPoolSize {
    descriptor_type: i32,
    descriptor_count: u32,
}

#[repr(C)]
struct VkDescriptorPoolCreateInfo {
    s_type: i32,
    p_next: *const c_void,
    flags: u32,
    max_sets: u32,
    pool_size_count: u32,
    pool_sizes: *const VkDescriptorPoolSize,
}

#[repr(C)]
struct VkDescriptorSetAllocateInfo {
    s_type: i32,
    p_next: *const c_void,
    descriptor_pool: VkDescriptorPool,
    descriptor_set_count: u32,
    set_layouts: *const VkDescriptorSetLayout,
}

#[repr(C)]
struct VkDescriptorBufferInfo {
    buffer: VkBuffer,
    offset: u64,
    range: u64,
}

#[repr(C)]
struct VkWriteDescriptorSet {
    s_type: i32,
    p_next: *const c_void,
    dst_set: VkDescriptorSet,
    dst_binding: u32,
    dst_array_element: u32,
    descriptor_count: u32,
    descriptor_type: i32,
    image_info: *const c_void,
    buffer_info: *const VkDescriptorBufferInfo,
    texel_buffer_view: *const u64,
}
type CreateDescriptorSetLayout = unsafe extern "system" fn(
    VkDevice,
    *const VkDescriptorSetLayoutCreateInfo,
    *const VkAllocationCallbacks,
    *mut VkDescriptorSetLayout,
) -> VkResult;
type DestroyDescriptorSetLayout =
    unsafe extern "system" fn(VkDevice, VkDescriptorSetLayout, *const VkAllocationCallbacks);
type CreateDescriptorPool = unsafe extern "system" fn(
    VkDevice,
    *const VkDescriptorPoolCreateInfo,
    *const VkAllocationCallbacks,
    *mut VkDescriptorPool,
) -> VkResult;
type DestroyDescriptorPool =
    unsafe extern "system" fn(VkDevice, VkDescriptorPool, *const VkAllocationCallbacks);
type AllocateDescriptorSets = unsafe extern "system" fn(
    VkDevice,
    *const VkDescriptorSetAllocateInfo,
    *mut VkDescriptorSet,
) -> VkResult;
type UpdateDescriptorSets =
    unsafe extern "system" fn(VkDevice, u32, *const VkWriteDescriptorSet, u32, *const c_void);
type BindSets = unsafe extern "system" fn(
    VkCommandBuffer,
    i32,
    VkPipelineLayout,
    u32,
    u32,
    *const u64,
    u32,
    *const u32,
);
#[derive(Clone, Copy)]
pub(super) struct Api {
    create_layout: CreateDescriptorSetLayout,
    destroy_layout: DestroyDescriptorSetLayout,
    create_pool: CreateDescriptorPool,
    destroy_pool: DestroyDescriptorPool,
    sets: AllocateDescriptorSets,
    update: UpdateDescriptorSets,
    bind_sets: BindSets,
    create_buffer: PfnCreateBuffer,
    destroy_buffer: PfnDestroyBuffer,
    requirements: PfnGetBufferMemoryRequirements,
    allocate: PfnAllocateMemory,
    free: PfnFreeMemory,
    bind: PfnBindBufferMemory,
    map: PfnMapMemory,
    unmap: PfnUnmapMemory,
}
impl Api {
    pub(super) unsafe fn load(next: PfnGetDeviceProcAddr, device: VkDevice) -> Option<Self> {
        macro_rules! get {
            ($name:literal,$ty:ty) => {{
                // SAFETY: each core Vulkan command is paired with its ABI below.
                let raw = unsafe { next(device, concat!("vk", $name, "\0").as_ptr().cast()) }?;
                unsafe { std::mem::transmute::<unsafe extern "system" fn(), $ty>(raw) }
            }};
        }
        Some(Self {
            create_layout: get!("CreateDescriptorSetLayout", CreateDescriptorSetLayout),
            destroy_layout: get!("DestroyDescriptorSetLayout", DestroyDescriptorSetLayout),
            create_pool: get!("CreateDescriptorPool", CreateDescriptorPool),
            destroy_pool: get!("DestroyDescriptorPool", DestroyDescriptorPool),
            sets: get!("AllocateDescriptorSets", AllocateDescriptorSets),
            update: get!("UpdateDescriptorSets", UpdateDescriptorSets),
            bind_sets: get!("CmdBindDescriptorSets", BindSets),
            create_buffer: get!("CreateBuffer", PfnCreateBuffer),
            destroy_buffer: get!("DestroyBuffer", PfnDestroyBuffer),
            requirements: get!(
                "GetBufferMemoryRequirements",
                PfnGetBufferMemoryRequirements
            ),
            allocate: get!("AllocateMemory", PfnAllocateMemory),
            free: get!("FreeMemory", PfnFreeMemory),
            bind: get!("BindBufferMemory", PfnBindBufferMemory),
            map: get!("MapMemory", PfnMapMemory),
            unmap: get!("UnmapMemory", PfnUnmapMemory),
        })
    }
    unsafe fn with_layout<T>(
        self,
        device: VkDevice,
        create: impl FnOnce(u64) -> Option<T>,
    ) -> Option<T> {
        let binding = VkDescriptorSetLayoutBinding {
            binding: 0,
            descriptor_type: STORAGE_BUFFER,
            descriptor_count: 1,
            stage_flags: VK_SHADER_STAGE_FRAGMENT_BIT,
            immutable_samplers: null(),
        };
        let info = VkDescriptorSetLayoutCreateInfo {
            s_type: 32,
            p_next: null(),
            flags: 0,
            binding_count: 1,
            bindings: &raw const binding,
        };
        let mut layout = 0;
        // SAFETY: set allocation and pipeline creation use identical layouts.
        if unsafe { (self.create_layout)(device, &raw const info, null(), &raw mut layout) }
            != VK_SUCCESS
        {
            return None;
        }
        let result = create(layout);
        unsafe { (self.destroy_layout)(device, layout, null()) };
        result
    }
}
pub(super) unsafe fn pipeline(
    device: VkDevice,
    f: DeviceFunctions,
    pass: VkRenderPass,
) -> Option<(VkPipelineLayout, VkPipeline)> {
    unsafe {
        f.notice?.with_layout(device, |layout| {
            super::create_overlay_pipeline(device, f, pass, true, layout)
        })
    }
}
#[derive(Default)]
pub(super) struct Surface {
    buffer: VkBuffer,
    memory: VkDeviceMemory,
    mapped: usize,
    pool: u64,
    set: u64,
    receipts: [Option<notice::Receipt>; MAX_QUEUE_CONTEXTS],
    menus: [Option<ReplayMenuTelemetry>; MENU_SLOTS],
    scratch: Vec<u8>,
}
impl Surface {
    pub(super) unsafe fn new(device: VkDevice, api: Api, coherent: u32) -> Option<Self> {
        if coherent == 0 {
            return None;
        }
        let mut surface = Self::default();
        surface.scratch.try_reserve_exact(menu::BYTES).ok()?;
        surface.scratch.resize(menu::BYTES, 0);
        // SAFETY: only successfully created handles are retained for teardown.
        if unsafe { surface.init(device, api, coherent) }.is_none() {
            unsafe { surface.destroy(device, api) };
            return None;
        }
        Some(surface)
    }
    unsafe fn init(&mut self, device: VkDevice, api: Api, coherent: u32) -> Option<()> {
        let info = VkBufferCreateInfo {
            s_type: VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
            p_next: null(),
            flags: 0,
            size: SIZE,
            usage: 0x20,
            sharing_mode: VK_SHARING_MODE_EXCLUSIVE,
            queue_family_index_count: 0,
            queue_family_indices: null(),
        };
        let mut buffer = 0;
        // SAFETY: initialization has exclusive ownership. No command buffer
        // references these resources until binding and descriptor update finish.
        unsafe {
            if (api.create_buffer)(device, &raw const info, null(), &raw mut buffer) != VK_SUCCESS {
                return None;
            }
            self.buffer = buffer;
            let mut req = VkMemoryRequirements {
                size: 0,
                alignment: 0,
                memory_type_bits: 0,
            };
            (api.requirements)(device, buffer, &raw mut req);
            let types = req.memory_type_bits & coherent;
            if types == 0 || req.size < SIZE {
                return None;
            }
            let alloc = VkMemoryAllocateInfo {
                s_type: VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                p_next: null(),
                allocation_size: req.size,
                memory_type_index: types.trailing_zeros(),
            };
            let mut memory = 0;
            if (api.allocate)(device, &raw const alloc, null(), &raw mut memory) != VK_SUCCESS {
                return None;
            }
            self.memory = memory;
            if (api.bind)(device, buffer, memory, 0) != VK_SUCCESS {
                return None;
            }
            let mut mapped = null_mut();
            if (api.map)(device, memory, 0, SIZE, 0, &raw mut mapped) != VK_SUCCESS {
                return None;
            }
            self.mapped = mapped.expose_provenance();
            let size = VkDescriptorPoolSize {
                descriptor_type: STORAGE_BUFFER,
                descriptor_count: 1,
            };
            let pool_info = VkDescriptorPoolCreateInfo {
                s_type: 33,
                p_next: null(),
                flags: 0,
                max_sets: 1,
                pool_size_count: 1,
                pool_sizes: &raw const size,
            };
            let mut pool = 0;
            if (api.create_pool)(device, &raw const pool_info, null(), &raw mut pool) != VK_SUCCESS
            {
                return None;
            }
            self.pool = pool;
            api.with_layout(device, |layout| {
                let info = VkDescriptorSetAllocateInfo {
                    s_type: 34,
                    p_next: null(),
                    descriptor_pool: pool,
                    descriptor_set_count: 1,
                    set_layouts: &raw const layout,
                };
                ((api.sets)(device, &raw const info, &raw mut self.set) == VK_SUCCESS).then_some(())
            })?;
            let data = VkDescriptorBufferInfo {
                buffer,
                offset: 0,
                range: SIZE,
            };
            let write = VkWriteDescriptorSet {
                s_type: 35,
                p_next: null(),
                dst_set: self.set,
                dst_binding: 0,
                dst_array_element: 0,
                descriptor_count: 1,
                descriptor_type: STORAGE_BUFFER,
                image_info: null(),
                buffer_info: &raw const data,
                texel_buffer_view: null(),
            };
            (api.update)(device, 1, &raw const write, 0, null());
        }
        Some(())
    }
    pub(super) unsafe fn destroy(&self, device: VkDevice, api: Api) {
        // SAFETY: called during setup rollback or after queue work has ended.
        unsafe {
            if self.pool != 0 {
                (api.destroy_pool)(device, self.pool, null());
            }
            if self.mapped != 0 {
                (api.unmap)(device, self.memory);
            }
            if self.buffer != 0 {
                (api.destroy_buffer)(device, self.buffer, null());
            }
            if self.memory != 0 {
                (api.free)(device, self.memory, null());
            }
        }
    }
    pub(super) unsafe fn prepare_menu(
        &mut self,
        key: ReplayMenuTelemetry,
        available: impl Fn(usize) -> bool,
    ) -> Option<(usize, Binding)> {
        let slot = self
            .menus
            .iter()
            .position(|cached| *cached == Some(key))
            .or_else(|| self.menus.iter().position(Option::is_none))
            .or_else(|| (0..MENU_SLOTS).find(|&slot| available(slot)))?;
        let offset = MENU_OFFSET + slot * menu::BYTES;
        if self.menus[slot] != Some(key) {
            // Compose on ordinary CPU memory. Mapped GPU memory may be
            // write-combined, so write contiguous rows without reading back.
            menu::paint(&mut self.scratch, key);
            for range in menu::upload_ranges(self.menus[slot], key) {
                if range.is_empty() {
                    continue;
                }
                let destination = self.mapped + offset + range.start;
                let rows = &self.scratch[range];
                // SAFETY: the slot is unused or all previous readers signaled.
                // The checked scratch slice fits at the same offset in the slot.
                unsafe {
                    std::ptr::copy_nonoverlapping(
                        rows.as_ptr(),
                        std::ptr::with_exposed_provenance_mut(destination),
                        rows.len(),
                    );
                }
            }
            self.menus[slot] = Some(key);
        }
        Some((
            slot,
            Binding {
                set: self.set,
                first: u32::try_from(offset / 4).ok()?,
            },
        ))
    }
    pub(super) unsafe fn prepare(&mut self, slot: usize, receipt: notice::Receipt) -> Binding {
        let offset = slot * notice::BYTES;
        if self.receipts[slot] != Some(receipt) {
            // SAFETY: each fixed slot has its own signaled frame fence. No other
            // queue uses this allocation. Submission makes coherent writes visible.
            let pixels = unsafe {
                std::slice::from_raw_parts_mut(
                    std::ptr::with_exposed_provenance_mut(self.mapped + offset),
                    notice::BYTES,
                )
            };
            receipt.paint(pixels);
            self.receipts[slot] = Some(receipt);
        }
        Binding {
            set: self.set,
            first: u32::try_from(offset / 4).expect("bounded slot"),
        }
    }
}
#[derive(Clone, Copy)]
pub(super) struct Binding {
    set: u64,
    first: u32,
}
impl Binding {
    #[expect(
        clippy::cast_precision_loss,
        reason = "viewport coordinates are bounded by swapchain dimensions"
    )]
    pub(super) unsafe fn draw(
        self,
        f: DeviceFunctions,
        cmd: VkCommandBuffer,
        target: RenderTarget,
        plan: &super::OverlayPlan,
    ) {
        let Some(api) = f.notice else { return };
        let (layout, pipeline) = target.notice_pipeline;
        let scale = super::effective_scale_percent(target.extent, plan);
        let (x, y) = super::overlay_origin(target.extent, plan, scale);
        let (source_width, source_height, alpha) =
            if plan.placement == super::OverlayPlacement::ReplayMenu {
                (menu::RASTER_WIDTH, menu::RASTER_HEIGHT, 255)
            } else {
                (plan.width, plan.height, u32::from(plan.animation_progress))
            };
        let x = (x - (255 - alpha.cast_signed()) * 10 / 255).max(0);
        let width = plan.width * u32::from(scale) / 100;
        let height = plan.height * u32::from(scale) / 100;
        if width == 0 || height == 0 || y < 0 {
            return;
        }
        let view = VkViewport {
            x: x as f32,
            y: y as f32,
            width: width as f32,
            height: height as f32,
            min_depth: 0.,
            max_depth: 1.,
        };
        let rect = super::clear_rect(x, y, width, height).rect;
        let args = [
            self.first,
            source_width,
            source_height,
            alpha,
            u32::from(target.srgb_attachment)
                | (u32::from((width, height) == (source_width, source_height)) << 1),
        ];
        // SAFETY: this pipeline is compatible with the target pass, the set
        // points to the queue's live buffer and the shader reads only this slot.
        unsafe {
            (f.cmd_bind_pipeline)(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
            (api.bind_sets)(
                cmd,
                VK_PIPELINE_BIND_POINT_GRAPHICS,
                layout,
                0,
                1,
                &raw const self.set,
                0,
                null(),
            );
            (f.cmd_set_viewport)(cmd, 0, 1, &raw const view);
            (f.cmd_set_scissor)(cmd, 0, 1, &raw const rect);
            (f.cmd_set_blend_constants)(cmd, [1f32; 4].as_ptr());
            (f.cmd_push_constants)(
                cmd,
                layout,
                VK_SHADER_STAGE_FRAGMENT_BIT,
                0,
                20,
                args.as_ptr().cast(),
            );
            (f.cmd_draw)(cmd, 3, 1, 0, 0);
        }
    }
}

pub(super) fn memory_types(properties: &VkPhysicalDeviceMemoryProperties) -> u32 {
    let flags = VK_MEMORY_PROPERTY_HOST_COHERENT_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT;
    properties
        .memory_types
        .iter()
        .take(properties.memory_type_count as usize)
        .enumerate()
        .filter(|(_, memory)| memory.property_flags & flags == flags)
        .fold(0, |mask, (i, _)| mask | (1 << i))
}
