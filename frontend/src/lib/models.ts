/** 后端白名单内的模型，与 CLAUDE.md / 后端 spec 保持一致。 */
export const FLASH_MODEL = "deepseek-flash";
export const PRO_MODEL = "deepseek-v4-pro";

export const MODELS: readonly string[] = [FLASH_MODEL, PRO_MODEL];

/**
 * DeepSeek 服务端限制：只有 flash 支持 server_tool_use（联网工具）。
 * v4-pro 携带 tools 参数会返回 400。前端据此禁用联网开关。
 */
export const WEB_SEARCH_MODELS: readonly string[] = [FLASH_MODEL];

export function supportsWebSearch(model: string): boolean {
  return WEB_SEARCH_MODELS.includes(model);
}
