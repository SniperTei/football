<template>
  <div class="chat-page">
    <div class="chat-header">
      <span class="chat-title">AI 助手</span>
      <el-button size="small" text type="primary" :disabled="sending" @click="handleReset">
        清空会话
      </el-button>
    </div>

    <div ref="listRef" class="chat-messages">
      <div v-if="messages.length === 0" class="chat-empty">
        <p>试试问我：</p>
        <p>· 上周比赛谁进球了？</p>
        <p>· 录入一场比赛：我们 3:1 赢了 XX 队…</p>
        <p>· 发个报名预告 / 看看谁报名了</p>
      </div>

      <div
        v-for="(msg, i) in messages"
        :key="i"
        class="chat-row"
        :class="msg.type"
      >
        <div v-if="msg.type === 'tool'" class="bubble tool-bubble">
          ⚙ 调用工具 {{ msg.content }}
        </div>
        <div
          v-else-if="msg.type === 'assistant'"
          class="bubble assistant-bubble md-content"
          v-html="renderMarkdown(msg.content)"
        />
        <div v-else class="bubble user-bubble">
          {{ msg.content }}
        </div>
      </div>

      <div v-if="sending" class="chat-row assistant">
        <div class="bubble assistant-bubble thinking">思考中…</div>
      </div>
    </div>

    <div class="chat-input">
      <el-input
        v-model="input"
        type="textarea"
        :autosize="{ minRows: 1, maxRows: 4 }"
        placeholder="输入消息，Enter 发送，Shift+Enter 换行"
        :disabled="sending"
        @keydown.enter="handleKeydown"
      />
      <el-button type="primary" :loading="sending" :disabled="!input.trim()" @click="handleSend">
        发送
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { streamChat, resetChat } from '@/api/chat'

// 回答是模型生成的 markdown，先 sanitize 再渲染（防 XSS）
const renderMarkdown = (content: string): string =>
  DOMPurify.sanitize(marked.parse(content, { async: false }) as string)

interface ChatMessage {
  type: 'user' | 'assistant' | 'tool'
  content: string
}

const messages = ref<ChatMessage[]>([])
const input = ref('')
const sending = ref(false)
const listRef = ref<HTMLElement>()

// 会话历史在后端内存里，前端刷新后清空本地展示即可
onMounted(() => {
  messages.value = []
})

const scrollToBottom = () => {
  nextTick(() => {
    listRef.value?.scrollTo({ top: listRef.value.scrollHeight })
  })
}

const handleKeydown = (e: KeyboardEvent) => {
  if (e.shiftKey) return
  e.preventDefault()
  handleSend()
}

const handleSend = async () => {
  const text = input.value.trim()
  if (!text || sending.value) return

  input.value = ''
  messages.value.push({ type: 'user', content: text })
  sending.value = true
  scrollToBottom()

  try {
    await streamChat(text, {
      onToolCall: (name, args) => {
        const brief = JSON.stringify(args)
        messages.value.push({
          type: 'tool',
          content: `${name}(${brief.length > 60 ? brief.slice(0, 60) + '…' : brief})`
        })
        scrollToBottom()
      },
      onAnswer: (content) => {
        messages.value.push({ type: 'assistant', content })
        scrollToBottom()
      },
      onError: (message) => {
        messages.value.push({ type: 'assistant', content: `出错了：${message}` })
        scrollToBottom()
      }
    })
  } catch (e: any) {
    ElMessage.error(e.message || '发送失败')
    messages.value.push({ type: 'assistant', content: `发送失败：${e.message || '未知错误'}` })
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

const handleReset = async () => {
  try {
    await resetChat()
    messages.value = []
    ElMessage.success('会话已清空')
  } catch {
    // 错误提示由 axios 拦截器统一处理
  }
}
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 160px);
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  overflow: hidden;
}

.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid #ebeef5;
}

.chat-title {
  font-weight: bold;
  font-size: 16px;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.chat-empty {
  color: #909399;
  font-size: 13px;
  line-height: 1.9;
  margin: auto;
  text-align: center;
}

.chat-row {
  display: flex;
}

.chat-row.user {
  justify-content: flex-end;
}

.chat-row.assistant {
  justify-content: flex-start;
}

.chat-row.tool {
  justify-content: center;
}

.bubble {
  max-width: 78%;
  padding: 8px 12px;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.6;
  word-break: break-word;
}

.bubble.assistant-bubble {
  background: #f4f4f5;
  color: #303133;
}

.bubble.user-bubble {
  background: #409eff;
  color: #fff;
  white-space: pre-wrap;
}

/* markdown 渲染内容（v-html 不带 scoped 属性，需 :deep） */
.md-content :deep(p) {
  margin: 0 0 6px;
}

.md-content :deep(p:last-child) {
  margin-bottom: 0;
}

.md-content :deep(ul),
.md-content :deep(ol) {
  margin: 4px 0;
  padding-left: 20px;
}

.md-content :deep(li) {
  margin: 2px 0;
}

.md-content :deep(h1),
.md-content :deep(h2),
.md-content :deep(h3),
.md-content :deep(h4) {
  font-size: 14px;
  font-weight: bold;
  margin: 8px 0 4px;
}

.md-content :deep(code) {
  background: rgba(0, 0, 0, 0.06);
  padding: 1px 4px;
  border-radius: 3px;
  font-size: 13px;
}

.md-content :deep(pre) {
  background: rgba(0, 0, 0, 0.06);
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
}

.md-content :deep(pre code) {
  background: transparent;
  padding: 0;
}

.md-content :deep(table) {
  border-collapse: collapse;
  margin: 6px 0;
  font-size: 13px;
}

.md-content :deep(th),
.md-content :deep(td) {
  border: 1px solid #dcdfe6;
  padding: 4px 8px;
}

.md-content :deep(blockquote) {
  margin: 4px 0;
  padding: 2px 10px;
  border-left: 3px solid #c0c4cc;
  color: #606266;
}

.md-content :deep(a) {
  color: #409eff;
}

.bubble.thinking {
  color: #909399;
}

.tool-bubble {
  background: transparent;
  border: 1px dashed #dcdfe6;
  color: #909399;
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 12px;
}

.chat-input {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  padding: 10px 16px;
  border-top: 1px solid #ebeef5;
}

.chat-input .el-button {
  flex-shrink: 0;
}

@media (max-width: 768px) {
  .chat-page {
    height: calc(100vh - 130px);
    border-radius: 0;
  }

  .chat-messages {
    padding: 10px;
  }

  .bubble {
    max-width: 92%;
    padding: 6px 10px;
  }

  .chat-input {
    padding: 8px 10px;
  }
}
</style>
