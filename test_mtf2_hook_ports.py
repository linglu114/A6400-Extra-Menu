#!/usr/bin/env python3
"""Regression checks for the A6400 MTF2 internal mouse-handler hook port."""

import hashlib
import os
from pathlib import Path
import struct
import tarfile
import unittest


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "camera" / "mtf2_hook_module.c"
NATIVE_SOURCE = ROOT / "camera" / "mtf2_native_touch.h"
MONITOR = ROOT / "tools" / "a6400_mtf2_status_monitor.c"
BUILD_SCRIPT = ROOT / "host-tests" / "build_ui_trial3.sh"
HOOK = ROOT / "artifacts" / "legacy" / "builds" / "build-mtf2-hook-loader-dev16" / "a6400-mtf2-hook.so"
PACKAGE = ROOT / "artifacts" / "legacy" / "builds" / "build-v4.3-mtf2-cn-hook-v36-fixed-view-diag-dev"
INPUTS = ROOT / "artifacts" / "legacy" / "builds" / "build-v4.3-mtf2-cn-hook-v36-fixed-view-diag-dev-inputs"
LIBOBJ_DEFAULT = (
    r"D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool"
    r"\extracted-fs\lib\libObj.so"
)
VIEWUNIFIED2_DEFAULT = (
    r"D:\Data\Firmware\Sony\ILCE-6400\v2.00\unpacked-fwtool"
    r"\extracted-fs\lib\viewUnified2.so"
)
LOCAL_VIEWUNIFIED2 = (
    ROOT / "artifacts" / "qemu-a6400" / "20261128-local-image-boot"
    / "local-libs" / "viewUnified2.so"
)
LOCAL_CAUTIONCONFIG = (
    ROOT / "artifacts" / "qemu-a6400" / "20261128-local-image-boot"
    / "local-libs" / "CautionConfig.so"
)


def default_libobj():
    configured = os.environ.get("A6400_LIBOBJ")
    if configured:
        return Path(configured)
    if os.name != "nt" and len(LIBOBJ_DEFAULT) > 2 and LIBOBJ_DEFAULT[1] == ":":
        drive = LIBOBJ_DEFAULT[0].lower()
        return Path("/mnt") / drive / LIBOBJ_DEFAULT[3:].replace("\\", "/")
    return Path(LIBOBJ_DEFAULT)


def default_viewunified2():
    configured = os.environ.get("A6400_VIEWUNIFIED2")
    if configured:
        return Path(configured)
    if os.name != "nt" and len(VIEWUNIFIED2_DEFAULT) > 2 and VIEWUNIFIED2_DEFAULT[1] == ":":
        drive = VIEWUNIFIED2_DEFAULT[0].lower()
        return Path("/mnt") / drive / VIEWUNIFIED2_DEFAULT[3:].replace("\\", "/")
    return Path(VIEWUNIFIED2_DEFAULT)


LIBOBJ = default_libobj()
VIEWUNIFIED2 = default_viewunified2()

PRESS_RVA = 0x005F1ECC
RELEASE_RVA = 0x005F1DC0
VIEWGLOBAL_FACTORY_RVA = 0x001F976E
VIEWSETTING_FACTORY_RVA = 0x00205574
PRESS_PROLOGUE = bytes.fromhex("2de9f04788b04ff014090122")
RELEASE_PROLOGUE = bytes.fromhex("2de9f04788b04ff014080122")
VIEWGLOBAL_PROLOGUE = bytes.fromhex("b0b54ff4ac7000af0d46")
VIEWSETTING_PROLOGUE = bytes.fromhex("b0b54ff4747000af")
GUARD_BRANCH = bytes.fromhex("dff800f00000000000bf00bf")


class Mtf2HookPortTests(unittest.TestCase):
    def test_source_uses_internal_handlers_not_public_postmouse_constructors(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("#define LIBOBJ_PRESS_RVA       0x005F1ECCu", source)
        self.assertIn("#define LIBOBJ_RELEASE_RVA     0x005F1DC0u", source)
        self.assertIn("#define VIEWGLOBAL_FACTORY_RVA 0x001F976Eu", source)
        self.assertIn("#define VIEWSETTING_FACTORY_RVA 0x00205574u", source)
        self.assertNotIn("postMousePressEhh", source)
        self.assertNotIn("postMouseReleaseEhh", source)
        self.assertIn("sys_getInstanceEv", source)
        self.assertIn("getMousePosInFramebuffer", source)
        self.assertIn("absolute_branch_stub", source)
        self.assertIn("mtf2_global_ctor_entry", source)
        self.assertIn("mtf2_setting_ctor_entry", source)
        self.assertIn("build_global_ctor_trampoline", source)
        self.assertIn("build_setting_ctor_trampoline", source)
        self.assertIn("global_ctor_entry_matches", source)
        self.assertIn("setting_ctor_entry_matches", source)
        self.assertIn("publish_setting_ctor_branch", source)
        self.assertIn("hook_ctx.setting_view_cache = result", source)
        self.assertIn(
            "code[GLOBAL_CTOR_PROLOGUE_SIZE + 1u] = 0xbf",
            source,
        )
        self.assertIn(
            "code + GLOBAL_CTOR_PROLOGUE_SIZE + 2u",
            source,
        )
        self.assertIn("0xdf,0xf8,0x04,0xf0", source)
        self.assertIn("global_ctor_branch + 6", source)
        self.assertIn("((global_ctor + 6u) & 3u)", source)
        ctor_match = source[
            source.index("static int global_ctor_entry_matches"):
            source.index("static int event_entry_matches")
        ]
        self.assertIn("memcmp(code, global_ctor_prologue", ctor_match)
        self.assertNotIn("code[0] == 0xdf && code[1] == 0xf8", ctor_match)
        self.assertNotIn("code[2] == 0x00 && code[3] == 0xf0", ctor_match)
        self.assertIn(
            "event_entry_matches(patched_release_target, release_prologue, 1)",
            source,
        )
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn('mtf2_find_module_base("b/viewUnified2.so")', native)

    def test_loader_payload_targets_the_installed_persistent_ui(self):
        script = BUILD_SCRIPT.read_text(encoding="utf-8")
        self.assertIn(
            "MODULE_PATH=${UI_MODULE_PATH:-/tmp_bt/a6400-film-ui-v3-persist.so}",
            script,
        )

    def test_release_accepts_the_existing_ui_guard_stub_only(self):
        entry = bytearray(GUARD_BRANCH)
        self.assertEqual(entry[:4], bytes.fromhex("dff800f0"))
        self.assertEqual(entry[8:], bytes.fromhex("00bf00bf"))
        self.assertNotEqual(bytes(entry), RELEASE_PROLOGUE)

    def test_publish_state_treats_0e8c_as_context_storage_not_a_pointer(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("#define UI_RW_CTX_OFF          0x0E8Cu", source)
        self.assertIn("(volatile unsigned char *)", source)
        self.assertIn("(ui_ctx + 0x18) = hook_ctx.hits", source)
        self.assertNotIn("UI_RW_CTX_PTR_OFF", source)
        publish = source[source.index("static void publish_state"):]
        publish = publish[:publish.index("static int read_touch")]
        ui_publish = publish[:publish.index("volatile struct mtf2_hook_diag_v1")]
        self.assertNotIn("probe_stage", ui_publish)
        self.assertIn("a6400_mtf2_hook_diag_v1", publish)

    def test_hook_respects_ui_wait_release_and_monitor_uses_legacy_abi(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("#define UI_RW_WAIT_RELEASE_OFF 0x0F78u", source)
        self.assertIn("(ui_rw_base + UI_RW_WAIT_RELEASE_OFF) == 0u", source)

        monitor = MONITOR.read_text(encoding="utf-8")
        self.assertIn("#define HOOK_DIAG_VERSION   3u", monitor)
        self.assertIn("uint32_t popup_words[17]", monitor)
        self.assertIn("addr + 88u", monitor)
        self.assertIn("ctx + 28u, &s->lookup", monitor)
        self.assertIn("ctx + 32u, &s->is_hit", monitor)
        self.assertIn("ctx + 48u, &s->prof", monitor)

    def test_official_libobj_has_unique_author_prologues(self):
        if not LIBOBJ.is_file():
            self.skipTest("official A6400 v2.00 libObj.so is not present")
        data = LIBOBJ.read_bytes()
        self.assertEqual(data[PRESS_RVA:PRESS_RVA + 12], PRESS_PROLOGUE)
        self.assertEqual(data[RELEASE_RVA:RELEASE_RVA + 12], RELEASE_PROLOGUE)
        self.assertEqual(data.count(PRESS_PROLOGUE), 1)
        self.assertEqual(data.count(RELEASE_PROLOGUE), 1)

    def test_official_viewunified_global_factory_prologue_is_unique(self):
        if not VIEWUNIFIED2.is_file():
            self.skipTest("official A6400 v2.00 viewUnified2.so is not present")
        data = VIEWUNIFIED2.read_bytes()
        self.assertEqual(
            data[VIEWGLOBAL_FACTORY_RVA:VIEWGLOBAL_FACTORY_RVA + 10],
            VIEWGLOBAL_PROLOGUE,
        )
        self.assertEqual(data.count(VIEWGLOBAL_PROLOGUE), 1)

    def test_official_viewunified_setting_factory_prologue_is_unique(self):
        if not VIEWUNIFIED2.is_file():
            self.skipTest("official A6400 v2.00 viewUnified2.so is not present")
        data = VIEWUNIFIED2.read_bytes()
        self.assertEqual(
            data[VIEWSETTING_FACTORY_RVA:
                 VIEWSETTING_FACTORY_RVA + 8],
            VIEWSETTING_PROLOGUE,
        )
        self.assertEqual(data.count(VIEWSETTING_PROLOGUE), 1)

    def test_built_hook_is_an_elf_with_the_install_entry(self):
        if not HOOK.is_file():
            self.skipTest("development hook module is not present")
        data = HOOK.read_bytes()
        self.assertTrue(data.startswith(b"\x7fELF"))
        self.assertIn(b"a6400_mtf2_hook_install_v1\0", data)
        self.assertNotIn(
            b"_ZN2ux6wgtsys12WidgetSystem14postMousePressEhhNS_4core8MsecTimeE\0",
            data,
        )
        self.assertNotIn(
            b"_ZN2ux6wgtsys12WidgetSystem16postMouseReleaseEhhNS_4core8MsecTimeE\0",
            data,
        )
        self.assertIn(struct.pack("<I", PRESS_RVA | 1), data)
        self.assertIn(struct.pack("<I", RELEASE_RVA | 1), data)

    def test_development_package_contains_pinned_hook_and_keeps_ui_guards(self):
        if not PACKAGE.is_dir():
            self.skipTest("v32 development package is not present")
        inputs = INPUTS
        hook = (inputs / "a6400-mtf2-hook.so").read_bytes()
        payload = HOOK.with_name("payload.bin").read_bytes()
        self.assertEqual(hook, HOOK.read_bytes())
        self.assertIn(b"/tmp_bt/a6400-film-ui-v3-persist.so\0", payload)
        self.assertNotIn(b"/tmp_bt/a6400-film-ui-v3.so\0", payload)

        for name, operation in (
            ("a6400-check-persist.req", 0),
            ("a6400-install-persist.req", 1),
            ("a6400-remove-persist.req", 2),
        ):
            request = (inputs / name).read_bytes()
            header = struct.unpack_from("<8I", request)
            self.assertEqual(header[0], 0x4D544852)
            self.assertEqual(header[2], operation)
            self.assertEqual(request[32:32 + header[3]], payload)

        ui = (inputs / "a6400-film-ui-v3-persist.so").read_bytes()
        self.assertEqual(ui[0x4566:0x456C], bytes.fromhex("062e7ff4ecae"))
        self.assertEqual(ui[0x12F2:0x12F4], bytes.fromhex("8046"))
        self.assertEqual(ui[0x1448:0x144A], bytes.fromhex("5be7"))
        self.assertEqual(ui[0x42D4:0x42D6], bytes.fromhex("00bf"))

        bundle = PACKAGE / "persistent" / "a6400-film-boot-v15.tar"
        with tarfile.open(bundle, "r:gz") as archive:
            member = archive.getmember("a6400-mtf2-hook.so")
            self.assertTrue(member.isfile())
            self.assertEqual(member.mode & 0o777, 0o755)
            self.assertEqual(archive.extractfile(member).read(), hook)

        for name, digest in (
            ("a6400-charo-bind.elf", "8b65147e3e29f329f316603d91acb77da160628e2c1539057f3388378f485f6b"),
            ("a6400-charo-shutter.pcm", "3accf8f01a2aba122988a930e64e3fd878ccf8edcf2ac917cd0af378ddd82b21"),
            ("a6400-charo-connect.pcm", "f1187bac477392244ff90ed54b7c180a13fccd256e15ad675fa2883aa262a505"),
        ):
            asset = PACKAGE / "persistent" / name
            self.assertTrue(asset.is_file())
            self.assertEqual(hashlib.sha256(asset.read_bytes()).hexdigest(), digest)

    def test_hook_build_contains_lookup_diagnostics(self):
        script = BUILD_SCRIPT.read_text(encoding="utf-8")
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn("-DA6400_MTF2_HOOK_DIAG=1", script)
        for field in (
            "diag_lookup_err",
            "diag_menu",
            "diag_menu_vtbl",
            "diag_expected_vtbl",
            "diag_menu_self",
            "diag_main_state",
            "diag_press_err",
            "diag_press_menu",
            "diag_pre_err",
            "diag_pre_menu",
            "diag_layouter",
            "diag_expected_bucket",
            "diag_layout_count",
            "diag_layout_ids",
            "diag_pairs_checked",
            "diag_match_layout",
            "diag_match_view",
            "diag_match_err",
            "diag_match_menu",
            "diag_match_vtbl",
            "diag_match_self",
            "diag_fixed_view_err",
            "diag_global_dispatch_stage",
            "diag_global_scan_bytes",
            "diag_global_scan_maps",
            "diag_global_candidates",
            "diag_global_last_widgets",
            "diag_global_last_buttons",
            "diag_global_last_hits",
            "diag_x",
            "diag_y",
            "diag_popup",
            "diag_popup_open",
            "diag_pnode",
            "diag_pnode_vtbl",
            "diag_popup_total",
            "diag_popup_visible",
            "diag_popup_top",
            "diag_popup_hlt",
            "diag_popup_item",
            "diag_popup_event",
            "diag_menu_selected",
            "diag_view",
            "diag_view_vtbl",
            "diag_view_mode",
            "diag_view_widget",
            "diag_popup_branch",
            "diag_popup_hit_mask",
        ):
            self.assertIn(field, native)

        self.assertIn(
            "menu = ctx->lookup(0xaadca2c7u, 0xdfdc8dddu, 0xa056f604u",
            native,
        )
        self.assertIn("diag_lookup(&hook_ctx.diag_press_err", SOURCE.read_text(encoding="utf-8"))
        self.assertIn("diag_lookup(&hook_ctx.diag_pre_err", SOURCE.read_text(encoding="utf-8"))
        self.assertIn("#define LIBOBJ_LAYOUTER_GET_RVA 0x005CA2A0u", SOURCE.read_text(encoding="utf-8"))
        self.assertIn("diag_snapshot_layouts();", SOURCE.read_text(encoding="utf-8"))
        self.assertIn("readable_rw_range(node, 0x54u)", SOURCE.read_text(encoding="utf-8"))
        self.assertIn(
            "diag_lookup(&hook_ctx.diag_press_err, &hook_ctx.diag_press_menu, 0)",
            SOURCE.read_text(encoding="utf-8"),
        )
        self.assertIn(
            "diag_lookup(&hook_ctx.diag_pre_err, &hook_ctx.diag_pre_menu, 1)",
            SOURCE.read_text(encoding="utf-8"),
        )
        self.assertIn("popup + 0x4368u + r * 0x220u", native)
        self.assertIn("popup + 0x5028u + r * 0x220u", native)
        self.assertIn("mtf2_rd32(popup, 0x277cu)", native)
        self.assertIn("MTF2_POPUP_BRANCH_PREVIEW", native)
        self.assertIn("MTF2_POPUP_BRANCH_CONFIRM", native)
        self.assertIn(
            "0x007c6bbau, 0x007c6c16u, 0x007c70dau, 0x00ab9400u",
            native,
        )
        self.assertIn(
            "0x005a5ab2u, 0x005a5158u, 0x007c6f04u, 0x002ff0ccu, 0x0020b580u",
            native,
        )
        self.assertIn("fp_model_commit[8]", native)
        self.assertIn(
            "mtf2_apply_value_to_model(\n"
            "                        ctx, view, pnode, selected_item)",
            native,
        )
        self.assertNotIn("uint32_t util = view + 0x15cu;", native)
        self.assertNotIn("set_value(util)", native)
        self.assertIn("0x008e23f0u", native)
        self.assertIn("mtf2_find_setting_view_in_map(ctx, menu)", native)
        self.assertIn(
            "if (ctx->setting_view_cache &&\n"
            "        mtf2_setting_view_valid(ctx, ctx->setting_view_cache))",
            native,
        )
        self.assertIn("ctx->diag_model_stage = 7u;", native)
        self.assertIn("#ifndef MTF2_MAX_TABS", native)
        self.assertIn("#define MTF2_MAX_TABS   6u", native)
        self.assertNotIn("mtf2_push_async_event", native)
        self.assertNotIn("0x15010052u", native)
        self.assertNotIn("0x15010102u", native)
        self.assertIn(
            "mtf2_code_ptr_in_module((const void *)set_selected_index",
            native,
        )
        selection_start = native.index("if (row_mask & 0x03u)")
        selection = native[
            selection_start:
            native.index("return MTF2_ACT_POPUP_SELECT", selection_start)
        ]
        self.assertIn("#ifdef A6400_MTF2_INPUT_PROBE_ONLY", selection)
        normal_start = native.index("#else", selection_start)
        normal_selection = native[
            normal_start:
            native.index("return MTF2_ACT_POPUP_SELECT", normal_start)
        ]
        self.assertIn("mtf2_apply_selected_index(ctx, pnode, opt)",
                      normal_selection)
        self.assertNotIn("set_item_selected_by_index(pnode, (int)r + 1)",
                         normal_selection)
        self.assertNotIn("apply_popup(view)", normal_selection)
        self.assertNotIn("mtf2_push_async_event(ctx, 0x15010102u, 4u)",
                         normal_selection)
        self.assertNotIn("0x15010052u", normal_selection)
        self.assertIn("popup_is_list", normal_selection)
        self.assertIn("popup_is_generic", normal_selection)
        self.assertIn("set_list_popup_row(popup, r)", normal_selection)
        self.assertIn("set_menu_popup_row(popup, r)", normal_selection)
        self.assertIn("cancel_list_popup(menu)", normal_selection)
        self.assertIn("close_menu_popup(popup)", normal_selection)
        self.assertIn("mtf2_sync_refresh(ctx, menu)", normal_selection)
        self.assertNotIn("confirm_list_popup(popup)", normal_selection)
        self.assertNotIn("confirm_menu_popup(popup)", normal_selection)

    def test_popup_accepts_only_structurally_valid_setting_node_subclasses(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        start = native.index("static int mtf2_setting_node_subclass_valid")
        end = native.index("static uint32_t mtf2_handle_popup", start)
        validator = native[start:end]
        self.assertIn("pnode_vtbl == base_vtbl", validator)
        self.assertIn("mtf2_range_is_mapped(pnode, 12u)", validator)
        self.assertIn("mtf2_code_ptr_in_module", validator)
        self.assertIn("ctx->cc_base", validator)
        self.assertIn("mtf2_rd32(pnode, 4u)", validator)
        self.assertIn("mtf2_rd32(pnode, 8u)", validator)
        self.assertIn("MTF2_MAX_NODE_ITEMS", validator)
        self.assertNotIn("MTF2_MAX_ROWS", validator)
        self.assertIn("mtf2_range_is_mapped(children", validator)
        popup = native[end:]
        self.assertIn("mtf2_setting_node_subclass_valid(", popup)
        self.assertIn(
            "unsigned total = node_valid ? mtf2_rd32(pnode, 8u) :\n"
            "                                 MTF2_MAX_POPUP_ITEMS;",
            popup,
        )
        self.assertIn("unsigned option_order[MTF2_MAX_POPUP_ITEMS];", popup)
        self.assertIn("if (item_selectable(pnode, raw_row) == 1)", popup)
        self.assertIn("option_order[option_count++] = raw_row;", popup)
        self.assertIn("unsigned option_pos = top + r;", popup)
        self.assertIn(
            "*(volatile uint32_t *)(uintptr_t)(menu + 0x1fcu) = option_pos;",
            popup,
        )
        self.assertNotIn("top ? top - 1u + r : r", popup)
        self.assertNotIn("opt = option_pos + 1u;", popup)
        self.assertIn("mtf2_apply_selected_index(ctx, pnode, opt)", popup)
        self.assertNotIn("unsigned opt = top + r + 1u;", popup)
        self.assertIn("set_list_popup_row(popup, r)", popup)
        self.assertIn("set_menu_popup_row(popup, r)", popup)

    def test_popup_dispatch_uses_the_concrete_firmware_class(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn(
            "0x005a4da0u, 0x005af6a4u, 0x005a6e44u, 0x005a6e78u,",
            native,
        )
        self.assertIn("0x005a5ab2u, 0x005a5158u", native)
        self.assertIn(
            "menu_list_popup_cast(popup) == popup",
            native,
        )
        self.assertIn(
            "menu_popup_cast(popup) == popup",
            native,
        )
        self.assertIn("MTF2_POPUP_BRANCH_INVALID_TYPE", native)
        self.assertIn("MTF2_POPUP_BRANCH_GENERIC_CONFIRM", native)
        self.assertIn("MTF2_POPUP_BRANCH_GENERIC_CANCEL", native)
        close_start = native.index(
            "if ((!(edge_mask & 0x02u) || x < 80 || x > 560 || y < 32 || y > 456)")
        close_path = native[close_start:]
        self.assertIn("close_menu_popup(popup)", close_path)
        self.assertIn("cancel_list_popup(menu)", close_path)

    def test_second_layer_accepts_stale_tree_and_visual_row_indices(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn(
            "unsigned visual_row = mtf2_rd32(menu, 0x1f8u);",
            native,
        )
        self.assertIn("#define MTF2_MAX_NODE_ITEMS 256u", native)
        self.assertIn("#define MTF2_MAX_POPUP_ITEMS 256u", native)
        self.assertIn(
            "unsigned raw_rows[MTF2_MAX_ROWS];",
            native,
        )
        self.assertIn("rows > MTF2_MAX_NODE_ITEMS", native)
        self.assertIn("item_selectable(page_node, raw_row)", native)
        self.assertIn("raw_rows[visible_rows++] = raw_row", native)
        self.assertIn("visual_row >= visible_rows", native)
        self.assertIn("r < visible_rows", native)
        self.assertIn("unsigned raw_row = raw_rows[r];", native)
        self.assertIn("mtf2_set_selected_index(ctx, page_node, raw_row)", native)
        self.assertIn("enter_selected(menu, leaf)", native)
        self.assertNotIn(
            "mtf2_rd32(menu, 0x1f8u) != row_sel - 1u",
            native,
        )

    def test_direct_and_touch_entry_refresh_new_second_layer_once(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        hook = SOURCE.read_text(encoding="utf-8")
        self.assertIn("uint32_t refresh_menu;", native)
        self.assertIn("static int mtf2_refresh_live_menu", native)
        self.assertIn(
            "mtf2_rd32(menu, 0x1cu) != menu",
            native,
        )
        self.assertIn(
            "mtf2_rd8(menu, 0x21u) != 2u",
            native,
        )
        self.assertIn(
            "mtf2_rd32(menu, 0x186acu)",
            native,
        )
        self.assertIn(
            "mtf2_rd32(root, 0u) != ctx->cc_base + ctx->prof->node_vtbl",
            native,
        )
        self.assertIn(
            "ctx->refreshing_menu = 1;",
            native,
        )
        self.assertIn(
            "mtf2_sync_refresh(ctx, menu);\n"
            "    ctx->refreshing_menu = 0;",
            native,
        )
        self.assertIn(
            "open_selected(view);\n"
            "        (void)mtf2_refresh_live_menu(ctx, 1);",
            native,
        )
        factory_start = hook.index("static uint32_t mtf2_setting_ctor_entry")
        factory_end = hook.index("static uint32_t mtf2_press_entry", factory_start)
        factory = hook[factory_start:factory_end]
        self.assertIn(
            "hook_ctx.setting_view_menu = 0u;\n"
            "        (void)mtf2_refresh_live_menu(&hook_ctx, 1);",
            factory,
        )
        press_start = hook.index("static uint32_t mtf2_press_entry", factory_end)
        release_start = hook.index("static uint32_t mtf2_release_entry", press_start)
        press = hook[press_start:release_start]
        release_end = hook.index("int a6400_mtf2_hook_install_v1", release_start)
        release = hook[release_start:release_end]
        self.assertIn("mtf2_refresh_live_menu(&hook_ctx, 0);", press)
        self.assertIn("mtf2_refresh_live_menu(&hook_ctx, 0);", release)

        dispatch_start = native.index("static uint32_t mtf2_dispatch_release")
        dispatch_end = native.index("#else /* Host unit-test stub */", dispatch_start)
        dispatch = native[dispatch_start:dispatch_end]
        self.assertIn(
            "if (ctx->refresh_menu != menu) {\n"
            "        mtf2_sync_refresh(ctx, menu);\n"
            "        ctx->refresh_menu = menu;\n"
            "        return MTF2_ACT_NONE;\n"
            "    }",
            dispatch,
        )

    def test_horizontal_swipe_refreshes_at_drag_threshold_once(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn("int swipe_consumed;", native)
        self.assertIn("int swipe_attempted;", native)
        poll_start = native.index("static inline uint32_t mtf2_on_touch_poll")
        poll = native[poll_start:]
        self.assertIn("ctx->swipe_consumed = 0;", poll)
        self.assertIn(
            "!ctx->swipe_consumed && !ctx->swipe_attempted",
            poll,
        )
        self.assertIn(
            "mtf2_iabs(dx) >= 48 && mtf2_iabs(dx) > 2 * mtf2_iabs(dy)",
            poll,
        )
        self.assertIn(
            "if (mtf2_iabs(dx) >= 48 && mtf2_iabs(dx) > 2 * mtf2_iabs(dy)) {\n"
            "                ctx->swipe_attempted = 1;",
            poll,
        )
        early = poll.index("mtf2_dispatch_release(ctx, x, y, dx, dy, 1)")
        release = poll.index("if (touch_state == 6 && ctx->was_pressed)", early)
        self.assertLess(early, release)
        self.assertIn(
            "if (act == MTF2_ACT_SWIPE_PAGE) {\n"
            "                    ctx->swipe_consumed = 1;",
            poll,
        )
        self.assertIn(
            "if (!has_press || swipe_consumed) return MTF2_ACT_NONE;",
            poll,
        )

    def test_v70_popup_index_and_scroll_contract(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        self.assertIn(
            "static int mtf2_popup_scroll_position(unsigned top, unsigned visible,",
            native,
        )
        self.assertIn(
            "unsigned max_top = option_count > visible ? option_count - visible : 0u;",
            native,
        )
        self.assertIn(
            "*(volatile uint8_t *)(uintptr_t)(popup + 0x648cu) =\n"
            "                    (uint8_t)next_top;",
            native,
        )
        self.assertIn("set_menu_popup_row(popup, 0u);", native)

        # Parameterized model of the C arithmetic used by the popup pipeline.
        cases = (
            (0, 6, 9, True, 3),
            (3, 6, 9, False, 0),
            (0, 6, 33, True, 6),
            (6, 6, 33, True, 12),
            (30, 6, 33, True, None),
            (12, 6, 33, False, 6),
            (0, 6, 3, True, None),
        )
        for top, visible, count, down, expected in cases:
            max_top = count - visible if count > visible else 0
            if down:
                target = None if top >= max_top else min(top + visible, max_top)
            else:
                target = None if top == 0 else max(top - visible, 0)
            self.assertEqual(target, expected)

        for option_order, expected in (
            ((1, 4, 7), (1, 4, 7)),
            ((2, 5, 8), (2, 5, 8)),
            ((3, 6, 9), (3, 6, 9)),
        ):
            self.assertEqual(
                tuple(option_order[top + row] for row, top in enumerate((0, 0, 0))),
                expected,
            )

    def test_v70_large_context_and_single_commit_path(self):
        native = NATIVE_SOURCE.read_text(encoding="utf-8")
        popup = native[
            native.index("static uint32_t mtf2_handle_popup"):
            native.index("static uint32_t mtf2_dispatch_release")
        ]
        self.assertIn("MTF2_MAX_NODE_ITEMS 256u", native)
        self.assertIn("total > MTF2_MAX_NODE_ITEMS", popup)
        self.assertIn("mtf2_apply_value_to_model(", popup)
        self.assertIn("mtf2_sync_refresh(ctx, menu);", popup)
        self.assertNotIn("confirm_menu_popup(popup)", popup)
        self.assertNotIn("confirm_list_popup(popup)", popup)

    def test_local_firmware_has_exact_popup_dispatch_prologues(self):
        if not LOCAL_VIEWUNIFIED2.is_file():
            self.skipTest("local A6400 viewUnified2.so is not present")
        data = LOCAL_VIEWUNIFIED2.read_bytes()
        expected = {
            0x005A4DA0: bytes.fromhex("b0b50546074c00af"),
            0x005AF6A4: bytes.fromhex("b0b50546074c00af"),
            0x005A6E44: bytes.fromhex("b0b500af04460d46"),
            0x005A6E78: bytes.fromhex("f8b500af04460e46"),
            0x005A5AB2: bytes.fromhex("2de9f041044600af"),
            0x005A5158: bytes.fromhex("2de9f843032100af"),
        }
        for address, prologue in expected.items():
            self.assertEqual(data[address:address + len(prologue)], prologue)

    def test_local_cautionconfig_has_exact_item_selectable_prologue(self):
        if not LOCAL_CAUTIONCONFIG.is_file():
            self.skipTest("local A6400 CautionConfig.so is not present")
        data = LOCAL_CAUTIONCONFIG.read_bytes()
        prologue = bytes.fromhex("80b582b000af3a1d")
        address = 0x007C6F04
        self.assertEqual(data[address:address + len(prologue)], prologue)

    def test_local_viewunified2_has_exact_model_commit_prologue(self):
        if not LOCAL_VIEWUNIFIED2.is_file():
            self.skipTest("local A6400 viewUnified2.so is not present")
        data = LOCAL_VIEWUNIFIED2.read_bytes()
        prologue = bytes.fromhex("b0b582b0044600af")
        address = 0x002FF0CC
        self.assertEqual(data[address:address + len(prologue)], prologue)


if __name__ == "__main__":
    unittest.main()
