// SPDX-License-Identifier: GPL-3.0-or-later

#include <filesystem>
#include <fstream>
#include <iterator>
#include <string_view>
#include <vector>

#include "core/file_sys/fssystem/fssystem_nca_file_system_driver.h"
#include "core/file_sys/fssystem/nxemup_encrypted_nca.h"
#include "core/file_sys/vfs/vfs_vector.h"
#include "yuzu_common/fs/path_util.h"

static std::vector<u8> Read(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
}

int main(int argc, char** argv) {
    if (argc != 2) {
        return 1;
    }
    const std::filesystem::path directory(argv[1]);
    Common::FS::SetAppDirectory(directory.string());
    for (const std::string_view mode : {"ctr", "xts", "title", "sparse", "ctr-ex", "nca2", "unordered"}) {
        const auto cipher = Read(directory / (std::string(mode) + ".nca"));
        const auto expected = Read(directory / (std::string(mode) + ".raw"));
        const auto file = std::make_shared<FileSys::VectorVfsFile>(cipher);
        const auto plain = FileSys::OpenEncryptedNca(file);
        if (!plain || plain->ReadBytes(expected.size(), 0xc00) != expected ||
            plain->ReadBytes(97, 0xc23) != std::vector<u8>(expected.begin() + 35, expected.begin() + 132)) {
            return 2;
        }
        FileSys::NcaReader reader;
        if (R_FAILED(reader.Initialize(file, {})) || reader.GetMagic() != FileSys::NcaHeader::MagicDecrypted) {
            return 3;
        }
    }
    const auto encrypted = std::make_shared<FileSys::VectorVfsFile>(Read(directory / "unordered.nca"));
    std::filesystem::rename(directory / "keys/title.keys", directory / "keys/title.backup");
    if (FileSys::OpenEncryptedNca(encrypted)) {
        return 5;
    }
    const auto package = std::make_shared<FileSys::VectorVfsDirectory>();
    for (const auto& entry : std::filesystem::directory_iterator(directory)) {
        if (entry.path().extension() == ".tik") {
            package->AddFile(std::make_shared<FileSys::VectorVfsFile>(Read(entry.path()), entry.path().filename().string()));
        }
    }
    const auto with_ticket = FileSys::OpenEncryptedNca(FileSys::WithPackageTickets(encrypted, package));
    const auto expected = Read(directory / "unordered.raw");
    if (!with_ticket || with_ticket->ReadBytes(expected.size(), 0xc00) != expected) {
        return 6;
    }
    std::filesystem::rename(directory / "keys/title.backup", directory / "keys/title.keys");
    if (!FileSys::OpenEncryptedNca(encrypted)) {
        return 7;
    }

    auto broken = Read(directory / "ctr.nca");
    broken[0x205] ^= 0x80;
    if (FileSys::OpenEncryptedNca(std::make_shared<FileSys::VectorVfsFile>(std::move(broken)))) {
        return 4;
    }
}
