import Combine
import Foundation

@MainActor
public final class PublishingViewModel: ObservableObject {
    public let repository: WorkflowRepository
    @Published public private(set) var plans: [PublishPlanDTO] = []
    @Published public private(set) var selected: PublishPlanDTO?
    @Published public private(set) var isBusy = false
    @Published public var message: String?
    @Published public var errorMessage: String?
    public init(repository: WorkflowRepository) { self.repository = repository }
    public func reset() { plans = []; selected = nil; message = nil; errorMessage = nil; isBusy = false }
    public func reload() async {
        do {
            plans = try await repository.listPublishPlans().items
            if let current = selected { selected = try await repository.getPublishPlan(current.id) }
            errorMessage = nil
        } catch { errorMessage = error.localizedDescription }
    }
    public func select(_ id: String) async {
        do { selected = try await repository.getPublishPlan(id); errorMessage = nil }
        catch { errorMessage = error.localizedDescription }
    }
    @discardableResult
    public func create(runId: String, title: String, description: String, platform: String, scheduledAt: String?) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true; defer { isBusy = false }
        do {
            let plan = try await repository.createPublishPlan(PublishPlanCreateRequest(runId: runId, title: title, description: description, platform: platform, scheduledAt: scheduledAt))
            message = "发布计划已创建；仅 Dry-run，不访问外部平台。"
            await reload(); await select(plan.id); return true
        } catch { errorMessage = error.localizedDescription; return false }
    }
    @discardableResult
    public func update(_ plan: PublishPlanDTO, title: String, description: String, platform: String, scheduledAt: String?) async -> Bool {
        guard !isBusy else { return false }
        isBusy = true; defer { isBusy = false }
        do {
            let updated = try await repository.updatePublishPlan(plan.id, request: PublishPlanUpdateRequest(title: title, description: description, platform: platform, scheduledAt: scheduledAt))
            message = "发布计划已更新，版本 \(updated.version)。"
            await reload(); await select(plan.id); return true
        } catch { errorMessage = error.localizedDescription; return false }
    }
    public func makePackage(_ plan: PublishPlanDTO) async {
        guard !isBusy else { return }
        isBusy = true; defer { isBusy = false }
        do {
            let package = try await repository.createPublishPackage(plan.id)
            message = "不可变发布包已生成 · SHA-256 \(package.packageSha256.prefix(12))…"
            await reload(); await select(plan.id)
        } catch { errorMessage = error.localizedDescription }
    }
    public func confirm(_ plan: PublishPlanDTO, simulate: String) async {
        guard !isBusy else { return }
        isBusy = true; defer { isBusy = false }
        do {
            let result = try await repository.confirmPublishPlan(plan.id, simulate: simulate)
            message = "Dry-run 回执：\(result.outcome) · 无网络/无浏览器/未公开发布"
            await reload(); await select(plan.id)
        } catch { errorMessage = error.localizedDescription }
    }
}
