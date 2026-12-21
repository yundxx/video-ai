import Foundation
import YunjianCore

enum LiveCheckError: Error, CustomStringConvertible {
    case failed(String)
    var description: String {
        switch self { case .failed(let message): return message }
    }
}

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw LiveCheckError.failed(message) }
}

@main
@MainActor
struct LiveBackendChecks {
    static func main() async {
        do {
            let base = ProcessInfo.processInfo.environment["CLOUDCUT_LIVE_BASE"] ?? "http://127.0.0.1:8000"
            let email = "swift-live-\(UUID().uuidString.prefix(10).lowercased())@example.com"
            let configuration = APIConfiguration(baseURL: URL(string: base)!)
            let tokenStore = SessionTokenStore(store: InMemoryCredentialStore())
            let services = AppServices(client: APIClient(configuration: configuration, tokenStore: tokenStore))
            let session = SessionViewModel(services: services)
            await session.register(
                email: email,
                password: "SwiftLivePass!2026",
                displayName: "Swift 实联验收",
                tenantName: "Swift 实联租户"
            )
            guard case .authenticated(let profile) = session.phase else {
                throw LiveCheckError.failed("register did not enter authenticated phase: \(session.errorMessage ?? "unknown")")
            }
            try require(profile.role == "owner" && profile.tenant.defaultVideoLimitFen == 1000, "owner/1000 defaults")
            try require(tokenStore.hasSession, "tokens must be present after login")
            let me = try await services.auth.me()
            try require(me.user.email == email && me.tenant.id == profile.tenant.id, "/auth/me roundtrip")

            let status = try await services.system.systemStatus()
            try require(status.database == "ok" && status.redis == "ok", "database/redis status \(status.database)/\(status.redis)")
            try require(status.ffmpeg == "available" && status.budgetHardCapFen == 1000, "ffmpeg/cap status")
            try require(status.paidProviderCallsEnabled == false, "M0 must keep paid provider calls disabled")

            let architecture = try await services.system.architecture()
            try require(architecture.stages.count == 19, "architecture must expose N01..N19")

            // M1 real-backend slice: project search/CRUD, atomic video+budget, multipart upload/dedup/preview download, rights, archive/restore.
            let workspace = services.workspace
            let m1Suffix = UUID().uuidString.prefix(8).lowercased()
            let project = try await workspace.createProject(name: "Swift M1 实联 \(m1Suffix)", description: "LiveBackendChecks")
            let found = try await workspace.listProjects(search: String(m1Suffix), status: "active")
            try require(found.total == 1 && found.items.first?.id == project.id, "project search/list roundtrip")
            let firstVideo = try await workspace.createVideo(
                projectId: project.id, title: "实联首条视频", description: "budget atomic", durationSeconds: 30, aspectRatio: "9:16"
            )
            try require(firstVideo.limitFen == 1000 && firstVideo.remainingFen == 1000 && firstVideo.hardCapFen == 1000, "video-created budget fields")
            let editedVideo = try await workspace.updateVideo(
                id: firstVideo.id, title: "实联首条视频（已编辑）", description: "updated",
                durationSeconds: .some(nil), aspectRatio: "1:1"
            )
            try require(editedVideo.title.contains("已编辑") && editedVideo.aspectRatio == "1:1" && editedVideo.targetDurationSeconds == nil, "video update and explicit duration clear")
            try require(editedVideo.budgetId == firstVideo.budgetId && editedVideo.limitFen == 1000, "video update keeps same budget")
            let updatedProject = try await workspace.updateProject(id: project.id, name: "Swift M1 实联改名 \(m1Suffix)", description: "已编辑")
            try require(updatedProject.name.contains("改名") && updatedProject.version == 2, "project update")

            let pngBase64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            guard let pngData = Data(base64Encoded: pngBase64) else { throw LiveCheckError.failed("embedded PNG invalid") }
            let localPNG = FileManager.default.temporaryDirectory.appendingPathComponent("swift-live-\(m1Suffix).png")
            try pngData.write(to: localPNG)
            defer { try? FileManager.default.removeItem(at: localPNG) }
            let progressRecorder = ProgressRecorder()
            let uploaded = try await workspace.uploadAsset(
                projectId: project.id, fileURL: localPNG, filename: "swift-live-\(m1Suffix).png",
                mimeType: "image/png", videoId: firstVideo.id,
                progress: { sent, total in progressRecorder.record(sent, total) }
            )
            try require(uploaded.asset.kind == "image" && uploaded.asset.sizeBytes == pngData.count && !uploaded.deduplicated, "multipart upload+ffprobe")
            let progressSamples = progressRecorder.snapshot()
            try require(!progressSamples.isEmpty && progressSamples.last!.sent > 0 && progressSamples.last!.total > 0, "real upload byte progress callback")
            try require(progressSamples.allSatisfy { $0.sent <= $0.total }, "upload progress stays within total")
            let duplicate = try await workspace.uploadAsset(projectId: project.id, fileURL: localPNG, filename: "swift-live-\(m1Suffix).png", mimeType: "image/png", videoId: firstVideo.id)
            try require(duplicate.deduplicated && duplicate.asset.objectKey == uploaded.asset.objectKey, "same-tenant blob dedup")
            let firstVersionId = uploaded.asset.currentVersionId!
            let downloaded = try await workspace.downloadAsset(uploaded.asset)
            let downloadedData = try Data(contentsOf: downloaded)
            try require(downloadedData == pngData, "authenticated asset content download")

            // M1.1 immutable versions, progress callback, real HTTP Range and version-bound rights.
            let redBase64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
            guard let redData = Data(base64Encoded: redBase64) else { throw LiveCheckError.failed("embedded red PNG invalid") }
            let localRed = FileManager.default.temporaryDirectory.appendingPathComponent("swift-live-\(m1Suffix)-v2.png")
            try redData.write(to: localRed)
            defer { try? FileManager.default.removeItem(at: localRed) }
            let versionProgress = ProgressRecorder()
            let versionUpload = try await workspace.uploadAssetVersion(
                assetId: uploaded.asset.id, fileURL: localRed,
                filename: "swift-live-\(m1Suffix)-v2.png", mimeType: "image/png",
                name: "实联图片第二版",
                progress: { sent, total in versionProgress.record(sent, total) }
            )
            let secondVersionId = versionUpload.version.id
            try require(versionUpload.version.versionNumber == 2 && versionUpload.version.isCurrent, "immutable version creation")
            try require(versionUpload.asset.currentVersionNumber == 2 && versionUpload.asset.sizeBytes == redData.count && versionUpload.asset.sha256 == versionUpload.version.sha256, "asset points at new version snapshot")
            try require(versionUpload.version.activeAuthorizationCount == 0 && versionUpload.asset.activeAuthorizationCount == 0, "new version starts unauthorized")
            try require(!versionProgress.snapshot().isEmpty, "version upload byte progress callback")
            let versionList = try await workspace.listAssetVersions(assetId: uploaded.asset.id, limit: 20, offset: 0)
            try require(versionList.total == 2 && versionList.items.map(\.versionNumber) == [2, 1], "version history list")
            let versionOneData = try Data(contentsOf: try await workspace.downloadAsset(uploaded.asset, versionId: firstVersionId))
            let versionTwoData = try Data(contentsOf: try await workspace.downloadAsset(uploaded.asset))
            try require(versionOneData == pngData && versionTwoData == redData, "old and current version content are distinct and retained")

            let media = try await workspace.streamingMedia(for: versionUpload.asset)
            var rangeRequest = URLRequest(url: media.url)
            for (key, value) in media.headers { rangeRequest.setValue(value, forHTTPHeaderField: key) }
            rangeRequest.setValue("bytes=0-15", forHTTPHeaderField: "Range")
            let (rangeBytes, rangeResponse) = try await URLSession.shared.data(for: rangeRequest)
            let rangeHTTP = rangeResponse as? HTTPURLResponse
            try require(rangeHTTP?.statusCode == 206 && rangeBytes == redData.prefix(16), "authenticated HTTP Range 206 from AVFoundation request")
            try require(rangeHTTP?.value(forHTTPHeaderField: "Content-Range") == "bytes 0-15/\(redData.count)", "HTTP Content-Range header")
            try require((rangeHTTP?.value(forHTTPHeaderField: "Accept-Ranges")) == "bytes", "HTTP Accept-Ranges header")

            let nowString = ISO8601DateFormatter().string(from: Date())
            let endString = ISO8601DateFormatter().string(from: Date().addingTimeInterval(86400))
            let grant = try await workspace.createAuthorization(
                assetId: uploaded.asset.id,
                request: AuthorizationCreateRequest(
                    subjectType: "asset", subjectName: "实联版权素材", scopes: ["edit", "publish"],
                    validFrom: nowString, validUntil: endString, evidenceRef: "vault://live/\(m1Suffix)", notes: "Swift live check",
                    assetVersionId: secondVersionId
                )
            )
            try require(grant.status == "active" && grant.scopes.contains("publish"), "authorization registration")
            try require(grant.assetVersionId == secondVersionId && grant.versionNumber == 2, "authorization binds exact asset version")
            let revoked = try await workspace.revokeAuthorization(grantId: grant.id, reason: "实联撤销")
            try require(revoked.status == "revoked" && revoked.recordStatus == "revoked", "authorization revocation")
            let grants = try await workspace.listAuthorizations(assetId: uploaded.asset.id)
            try require(grants.count == 1 && grants[0].status == "revoked", "authorization history list")
            let versionOneGrant = try await workspace.createAuthorization(
                assetId: uploaded.asset.id,
                request: AuthorizationCreateRequest(
                    subjectType: "asset", subjectName: "第一版版权证据", scopes: ["edit", "commercial_use"],
                    validFrom: nowString, validUntil: endString, evidenceRef: "vault://live/\(m1Suffix)/v1",
                    notes: "V1 only", assetVersionId: firstVersionId
                )
            )
            try require(versionOneGrant.assetVersionId == firstVersionId && versionOneGrant.versionNumber == 1, "grant targets historical version")
            let activatedOld = try await workspace.activateAssetVersion(assetId: uploaded.asset.id, versionId: firstVersionId)
            try require(activatedOld.currentVersionNumber == 1 && activatedOld.sha256 == uploaded.asset.sha256, "switch back to historical version snapshot")
            try require(activatedOld.activeAuthorizationCount == 1, "old version rights restored when activated")
            let activatedNew = try await workspace.activateAssetVersion(assetId: uploaded.asset.id, versionId: secondVersionId)
            try require(activatedNew.currentVersionNumber == 2 && activatedNew.activeAuthorizationCount == 0 && activatedNew.sha256 == versionUpload.version.sha256, "new version remains unauthorized and active pointer advances")
            let renamed = try await workspace.updateAsset(id: uploaded.asset.id, name: "实联图片已重命名")
            try require(renamed.name == "实联图片已重命名" && renamed.objectKey == activatedNew.objectKey, "asset rename keeps current object")

            // M1.1 many-to-many video sources with pinned asset versions and persisted order.
            let sourceImage = try await workspace.addVideoSource(videoId: firstVideo.id, assetId: uploaded.asset.id, role: "visual")
            let sourceReference = try await workspace.addVideoSource(videoId: firstVideo.id, assetId: duplicate.asset.id, role: "reference")
            try require(sourceImage.versionNumber == 2 && sourceImage.assetVersionId == secondVersionId && sourceImage.sortOrder == 0, "visual source pins current version")
            try require(sourceReference.versionNumber == 1 && sourceReference.assetId == duplicate.asset.id && sourceReference.sortOrder == 1, "same media asset can be referenced with another role")
            let updatedSourceRole = try await workspace.updateVideoSource(sourceId: sourceReference.id, role: "visual")
            try require(updatedSourceRole.role == "visual" && updatedSourceRole.sortOrder == 1, "source role update")
            let reorderedSources = try await workspace.reorderVideoSources(videoId: firstVideo.id, sourceIds: [sourceReference.id, sourceImage.id])
            try require(reorderedSources.map(\.id) == [sourceReference.id, sourceImage.id] && reorderedSources.map(\.sortOrder) == [0, 1], "video source reorder")
            let listedSources = try await workspace.listVideoSources(videoId: firstVideo.id, limit: 20, offset: 0)
            try require(listedSources.total == 2 && listedSources.items.first?.id == sourceReference.id, "video source list is paginated and ordered")
            let removedSource = try await workspace.removeVideoSource(sourceId: sourceReference.id)
            try require(removedSource.removed, "remove source link")
            let remainingSources = try await workspace.listVideoSources(videoId: firstVideo.id, limit: 20, offset: 0)
            try require(remainingSources.total == 1 && remainingSources.items.first?.id == sourceImage.id && remainingSources.items.first?.sortOrder == 0, "source removal compacts order and keeps asset")
            // Cancellation during disk-backed multipart preparation removes the temporary body and creates no asset.
            let largeWAV = FileManager.default.temporaryDirectory.appendingPathComponent("swift-live-cancel-\(m1Suffix).wav")
            defer { try? FileManager.default.removeItem(at: largeWAV) }
            var wavHeader = Data()
            func appendASCII(_ value: String) { wavHeader.append(contentsOf: value.utf8) }
            func appendLE32(_ value: UInt32) { var x = value.littleEndian; withUnsafeBytes(of: &x) { wavHeader.append(contentsOf: $0) } }
            func appendLE16(_ value: UInt16) { var x = value.littleEndian; withUnsafeBytes(of: &x) { wavHeader.append(contentsOf: $0) } }
            let dataBytes: UInt32 = 64 * 1024 * 1024
            appendASCII("RIFF"); appendLE32(36 + dataBytes); appendASCII("WAVE"); appendASCII("fmt "); appendLE32(16)
            appendLE16(1); appendLE16(1); appendLE32(8000); appendLE32(16000); appendLE16(2); appendLE16(16)
            appendASCII("data"); appendLE32(dataBytes)
            try wavHeader.write(to: largeWAV)
            let wavHandle = try FileHandle(forWritingTo: largeWAV)
            try wavHandle.truncate(atOffset: UInt64(44 + dataBytes))
            try wavHandle.close()
            let cancelRecorder = ProgressRecorder()
            let cancelledUpload = Task {
                try await workspace.uploadAsset(
                    projectId: project.id, fileURL: largeWAV, filename: "swift-live-cancel.wav", mimeType: "audio/wav",
                    progress: { sent, total in cancelRecorder.record(sent, total) }
                )
            }
            try await Task.sleep(nanoseconds: 1_000_000)
            cancelledUpload.cancel()
            var cancellationObserved = false
            do { _ = try await cancelledUpload.value }
            catch { cancellationObserved = true }
            try require(cancellationObserved, "cancelled multipart upload threw cancellation")
            let afterCancel = try await workspace.listAssets(projectId: project.id, kind: "audio", status: "active")
            try require(afterCancel.total == 0, "cancelled upload leaves no asset row")
            // Offset pagination params are exercised through the real Swift repository.
            _ = try await workspace.createProject(name: "Swift M1.1 分页 \(m1Suffix)", description: "")
            let pageOne = try await workspace.listProjects(search: "Swift M1", status: "active", limit: 1, offset: 0)
            let pageTwo = try await workspace.listProjects(search: "Swift M1", status: "active", limit: 1, offset: 1)
            try require(pageOne.total >= 2 && pageTwo.total == pageOne.total && pageOne.items.first?.id != pageTwo.items.first?.id, "offset pagination returns distinct pages with stable total")
            let assets = try await workspace.listAssets(projectId: project.id, kind: "image", status: "active")
            try require(assets.total == 2, "asset filter/list")
            let members = try await workspace.listMembers()
            try require(members.count == 1 && members[0].role == "owner", "member list")
            let archivedProject = try await workspace.archiveProject(id: project.id)
            try require(archivedProject.status == "archived", "project archive")
            let restoredProject = try await workspace.restoreProject(id: project.id)
            try require(restoredProject.status == "active", "project restore")

            // Lower the tenant default via authenticated API, then create a budget account and restore it.
            let loweredOK = await session.updateDefaultVideoLimit(800)
            try require(loweredOK, "lower default limit")
            guard case .authenticated(let lowered) = session.phase else { throw LiveCheckError.failed("limit update phase") }
            try require(lowered.tenant.defaultVideoLimitFen == 800, "lowered limit should be 800")
            let budget = try await services.budgets.createBudget(videoId: "swift-live-\(UUID().uuidString.prefix(8))")
            try require(budget.limitFen == 800 && budget.hardCapFen == 1000 && budget.remainingFen == 800, "budget hard cap fields")
            let secondVideo = try await workspace.createVideo(
                projectId: project.id, title: "降额后视频", description: "", durationSeconds: 15, aspectRatio: "16:9"
            )
            try require(secondVideo.limitFen == 800 && secondVideo.budgetId != firstVideo.budgetId, "new video uses lowered tenant default")
            let archivedVideo = try await workspace.archiveVideo(id: firstVideo.id)
            let restoredVideo = try await workspace.restoreVideo(id: firstVideo.id)
            try require(archivedVideo.budgetId == firstVideo.budgetId && restoredVideo.budgetId == firstVideo.budgetId && restoredVideo.limitFen == 1000, "archive never resets video budget")
            let archivedAsset = try await workspace.archiveAsset(id: uploaded.asset.id)
            let restoredAsset = try await workspace.restoreAsset(id: uploaded.asset.id)
            try require(archivedAsset.status == "archived" && restoredAsset.status == "active", "asset archive/restore")
            let restoredOK = await session.updateDefaultVideoLimit(1000)
            try require(restoredOK, "restore default")
            let last = try await services.budgets.listBudgets()
            try require(last.aggregate.budgetCount >= 1 && last.items.contains { $0.id == budget.id }, "budget list aggregate")
            let quote = try await services.budgets.quote(
                budgetId: budget.id,
                items: [QuoteItemRequest(provider: "not-configured", model: "none", capability: "llm", unit: "tokens", quantity: 10)]
            )
            try require(!quote.priced && quote.blockReason == "rate_not_found", "unknown rate must disable paid call")
            let ledger = try await services.budgets.ledger(budgetId: budget.id)
            try require(ledger.total == 0 && ledger.totalChargeFen == 0, "new budget ledger empty")
            let workspaceOverview = try await workspace.overview()
            try require(workspaceOverview.projects.active == 2 && workspaceOverview.videos.active == 2 && workspaceOverview.assets.active == 2, "workspace overview counts")

            await session.logout()
            guard case .signedOut = session.phase else { throw LiveCheckError.failed("logout should enter signedOut") }
            try require(!tokenStore.hasSession, "logout clears tokens")
            let output: [String: Any] = [
                "status": "passed",
                "base": base,
                "registered_owner": true,
                "tenant_limit_roundtrip": [1000, 800, 1000],
                "budget_limit_fen": budget.limitFen,
                "system": ["database": status.database, "redis": status.redis, "ffmpeg": status.ffmpeg, "chromium": status.chromium],
                "stages": architecture.stages.count,
                "unknown_rate": quote.blockReason ?? "",
                "m1": [
                    "project": project.name,
                    "videos": 2,
                    "first_video_budget_fen": firstVideo.limitFen,
                    "second_video_budget_fen": secondVideo.limitFen,
                    "assets": assets.total,
                    "deduplicated": duplicate.deduplicated,
                    "grant_status": revoked.status,
                    "members": members.count,
                    "overview_projects": workspaceOverview.projects.active
                ] as [String: Any],
                "m11": [
                    "asset_versions": versionList.total,
                    "version_bound_grants": true,
                    "historical_version_reactivated": true,
                    "video_sources_remaining": remainingSources.total,
                    "source_role_updated": updatedSourceRole.role,
                    "range_status": rangeHTTP?.statusCode ?? 0,
                    "range_bytes": rangeBytes.count,
                    "upload_progress_callbacks": progressSamples.count,
                    "version_upload_progress_callbacks": versionProgress.snapshot().count,
                    "cancelled_upload_observed": cancellationObserved,
                    "pagination_distinct_pages": pageOne.items.first?.id != pageTwo.items.first?.id,
                    "pagination_total": pageOne.total
                ] as [String: Any],
                "logout": session.phase.isSignedOut
            ]
            let data = try JSONSerialization.data(withJSONObject: output, options: [.sortedKeys])
            print(String(data: data, encoding: .utf8)!)
        } catch {
            fputs("LiveBackendChecks FAILED: \(error)\n", stderr)
            exit(1)
        }
    }
}

private final class ProgressRecorder: @unchecked Sendable {
    private let lock = NSLock()
    private var samples: [(sent: Int64, total: Int64)] = []

    func record(_ sent: Int64, _ total: Int64) {
        lock.lock()
        samples.append((sent, total))
        lock.unlock()
    }

    func snapshot() -> [(sent: Int64, total: Int64)] {
        lock.lock()
        defer { lock.unlock() }
        return samples
    }
}

private extension SessionPhase {
    var isSignedOut: Bool {
        if case .signedOut = self { return true }
        return false
    }
}
