// SPDX-License-Identifier: GPL-3.0-or-later

#include "firmware_install.cpp"
#include "core/file_sys/vfs/vfs_real.h"
#include "yuzu_common/logging/backend.h"

#include <iostream>

int main(int argc, char** argv) {
    if (argc != 2) {
        return 1;
    }
    const std::filesystem::path fixtures(argv[1]);
    Common::Log::DisableLoggingInTests();
    Common::FS::SetAppDirectory(fixtures.string());
    const auto vfs = std::make_shared<FileSys::RealVfsFilesystem>();
    for (const char* path : {"files", "firmware.zip", "firmware.dnsp", "firmware.dxci", "mixed", "mixed.zip", "mixed.dnsp"}) {
        Staging staging(vfs, nullptr);
        if (!staging.Prepare()) {
            return 2;
        }
        const auto result = staging.Fill(fixtures / path);
        if (std::string_view(path).starts_with("mixed")) {
            if (result != FirmwareInstallStatus::Encrypted) {
                std::cerr << "Mixed package result: " << static_cast<int>(result) << '\n';
                return 3;
            }
            continue;
        }
        Inspection inspection;
        if (result != FirmwareInstallStatus::Installed ||
            staging.Inspect(inspection) != FirmwareInstallStatus::Installed ||
            inspection.version.major != 21 || inspection.version.minor != 2 || inspection.version.micro != 3) {
            std::cerr << "Firmware staging failed for " << path << " with " << static_cast<int>(result) << '\n';
            return 4;
        }
    }
}
