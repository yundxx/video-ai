import Combine
import Foundation

@MainActor
public final class WorkflowViewModel: ObservableObject {
    public let repository: WorkflowRepository
    @Published public private(set) var definitions: [WorkflowDefinitionDTO] = []
    @Published public private(set) var runs: [WorkflowRunDTO] = []
    @Published public private(set) var selectedRun: WorkflowRunDetailDTO?
    @Published public private(set) var pendingReviews: [WorkflowTaskDTO] = []
    @Published public private(set) var isBusy = false
    @Published public private(set) var isLoading = false
    @Published public var message: String?
    @Published public var errorMessage: String?
    @Published public private(set) var editingDraft: WorkflowDefinitionDTO?

    public init(repository: WorkflowRepository) { self.repository = repository }

    public func reset() {
        definitions = []; runs = []; selectedRun = nil; pendingReviews = []
        message = nil; errorMessage = nil; isBusy = false; isLoading = false
        editingDraft = nil
    }

    public func reload() async {
        isLoading = true
        defer { isLoading = false }
        do {
            async let d = repository.listDefinitions()
            async let r = repository.listRuns(limit: 50)
            async let p = repository.pendingReviews()
            let (defs, pages, reviews) = try await (d, r, p)
            definitions = defs; runs = pages.items; pendingReviews = reviews; errorMessage = nil
            if let current = editingDraft {
                editingDraft = defs.first(where: { $0.id == current.id && $0.status == "draft" })
            } else {
                // Reopen the newest server-side draft after app relaunch/tenant reload.
                editingDraft = defs.first(where: { $0.status == "draft" })
            }
            if let current = selectedRun {
                selectedRun = try await repository.getRun(current.id)
            }
        } catch { errorMessage = error.localizedDescription }
    }

    public func selectRun(_ runId: String) async {
        do {
            selectedRun = try await repository.getRun(runId)
            errorMessage = nil
        } catch { errorMessage = error.localizedDescription }
    }

    @discardableResult
    public func startRun(projectId: String, videoId: String, title: String, idea: String, durationSeconds: Double, fps: Int) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true; message = nil; errorMessage = nil
        defer { isBusy = false }
        let input: [String: JSONValue] = [
            "idea": .string(idea),
            "timeline": .object([
                "aspect_ratio": .string("9:16"),
                "width": .number(270), "height": .number(480),
                "fps": .number(Double(fps)), "duration_seconds": .number(durationSeconds),
                "items": .object([:]),
            ]),
        ]
        do {
            let run = try await repository.createRun(projectId: projectId, videoId: videoId, title: title, inputJson: input)
            message = "已创建运行并固定定义版本；等待独立 worker 领取。预算仍为原视频账户。"
            await reload()
            await selectRun(run.id)
            return true
        } catch { errorMessage = error.localizedDescription; return false }
    }

    public func refreshSelected() async {
        guard let id = selectedRun?.id else { return }
        await selectRun(id)
    }

    public func cancelSelected() async {
        guard let id = selectedRun?.id, !isBusy else { return }
        isBusy = true; defer { isBusy = false }
        do {
            _ = try await repository.cancelRun(id)
            message = "运行已取消；历史任务与审核记录保留。"
            await reload(); await selectRun(id)
        } catch { errorMessage = error.localizedDescription }
    }

    public func approve(_ task: WorkflowTaskDTO, artifactId: String? = nil) async -> Bool {
        await decide(task, decision: "approved", reason: "", artifactId: artifactId)
    }

    public func reject(_ task: WorkflowTaskDTO, reason: String) async -> Bool {
        await decide(task, decision: "rejected", reason: reason, artifactId: nil)
    }

    private func decide(_ task: WorkflowTaskDTO, decision: String, reason: String, artifactId: String?) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true; defer { isBusy = false }
        do {
            _ = try await repository.decideReview(taskId: task.id, decision: decision, reason: reason, artifactId: artifactId)
            message = decision == "approved" ? "审核已批准并绑定当前产物；后续任务等待 worker。" : "已退回并创建新的不可变 revision；旧批准失效，预算不重置。"
            let runId = task.runId
            await reload(); await selectRun(runId)
            return true
        } catch { errorMessage = error.localizedDescription; return false }
    }

    public func downloadArtifact(_ artifact: WorkflowArtifactDTO) async -> URL? {
        do { return try await repository.downloadArtifact(artifact) }
        catch { errorMessage = error.localizedDescription; return nil }
    }

    @discardableResult
    public func createDraftFromDefault(name: String) async -> WorkflowDefinitionDTO? {
        guard let base = definitions.first(where: { $0.name == "default-n01-n19" && $0.status == "published" }), !isBusy else { return nil }
        isBusy = true; message = nil; errorMessage = nil
        defer { isBusy = false }
        do {
            let created = try await repository.createDefinition(name: name, definition: base.definition, publish: false)
            editingDraft = created
            message = "已从默认图创建草稿版本 \(created.version)，可在画布拖动节点并配置门禁/重试；保存后发布。"
            await reload()
            return created
        } catch { errorMessage = error.localizedDescription; return nil }
    }

    public func editDraft(_ definition: WorkflowDefinitionDTO) {
        guard definition.status == "draft" else { errorMessage = "已发布/归档定义不可变，请先创建草稿新版本"; return }
        editingDraft = definition
    }

    @discardableResult
    public func saveDraft(_ definition: [String: JSONValue]) async -> Bool {
        guard let current = editingDraft, !isBusy else { return false }
        isBusy = true; defer { isBusy = false }
        do {
            let updated = try await repository.updateDefinition(id: current.id, definition: definition)
            editingDraft = updated; message = "草稿已保存并重算校验摘要 \(updated.checksum.prefix(12))…"
            await reload(); return true
        } catch { errorMessage = error.localizedDescription; return false }
    }

    public func publishEditingDraft() async {
        guard let current = editingDraft, !isBusy else { return }
        isBusy = true; defer { isBusy = false }
        do {
            let published = try await repository.publishDefinition(id: current.id)
            editingDraft = nil; message = "草稿已发布为不可变定义 v\(published.version)"
            await reload()
        } catch { errorMessage = error.localizedDescription }
    }
}
