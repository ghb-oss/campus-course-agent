<template>
  <el-card class="chat-card">
    <template #header>
      <div class="header">
        <span style="font-size: 16px; font-weight: bold">AI 课程助手</span>
        <el-button text @click="clearChat">清空对话</el-button>
      </div>
    </template>

    <div ref="listRef" class="message-list">
      <div v-if="!messages.length" class="examples">
        <p>试试这样问：</p>
        <el-button v-for="q in examples" :key="q" round @click="send(q)">{{ q }}</el-button>
      </div>
      <div v-for="(msg, i) in messages" :key="i" :class="['message', msg.role]">
        <div class="bubble">
          <div v-if="msg.tools?.length" class="tools">
            <el-tag
              v-for="(tool, j) in msg.tools"
              :key="j"
              size="small"
              :type="tool.status === 'success' ? 'success' : 'danger'"
            >
              工具 {{ tool.name }} · {{ tool.detail || tool.status }}
            </el-tag>
          </div>
          <div v-if="msg.role === 'assistant'" class="md" v-html="renderMd(msg.content)"></div>
          <div v-else>{{ msg.content }}</div>
          <div v-if="msg.sources?.length" class="sources">
            出处：{{ msg.sources.map((s) => `《${s.material_name}》`).join('、') }}
          </div>
        </div>
      </div>
      <div v-if="statusText" class="status">{{ statusText }}</div>
    </div>

    <div class="input-row">
      <el-input
        v-model="input"
        type="textarea"
        :rows="2"
        placeholder="输入问题，例如：查我的课表 / 根据资料讲讲什么是 RAG / 保存学习计划：今晚复习 FastAPI"
        @keydown.enter.exact.prevent="send()"
      />
      <el-button v-if="loading" type="danger" @click="stop">停止</el-button>
      <el-button v-else type="primary" @click="send()">发送</el-button>
    </div>
  </el-card>
</template>

<script setup>
defineOptions({ name: 'AgentChat' })
import { nextTick, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { chatStreamApi } from '@/api/agent'

marked.setOptions({ gfm: true, breaks: true })

const examples = ['查我的课表', '我明天有什么课？', '保存学习计划：今晚复习 MCP 工具调用']
const messages = ref([])
const input = ref('')
const loading = ref(false)
const statusText = ref('')
const listRef = ref(null)
let controller = null

const renderMd = (text) =>
  DOMPurify.sanitize(marked.parse(String(text || '')), { USE_PROFILES: { html: true } })

const scrollBottom = async () => {
  await nextTick()
  if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
}

const clearChat = () => {
  messages.value = []
  statusText.value = ''
}

const stop = () => controller?.abort()

const send = async (preset) => {
  const text = (preset || input.value).trim()
  if (!text || loading.value) return
  input.value = ''
  const history = messages.value.map((m) => ({ role: m.role, content: m.content }))
  messages.value.push({ role: 'user', content: text })
  const assistant = { role: 'assistant', content: '', tools: [], sources: [] }
  messages.value.push(assistant)
  loading.value = true
  statusText.value = '正在思考…'
  controller = new AbortController()
  await scrollBottom()
  try {
    await chatStreamApi(
      { message: text, history },
      {
        onStatus: (t) => (statusText.value = t),
        onTool: (tool) => {
          assistant.tools.push(tool)
          statusText.value = `已调用工具 ${tool.name}`
        },
        onToken: (t) => {
          assistant.content += t
          statusText.value = ''
          scrollBottom()
        },
        onDone: (payload) => {
          if (payload.answer) assistant.content = payload.answer
          assistant.sources = payload.sources || []
          statusText.value = ''
        },
        onError: (err) => ElMessage.error(err.message)
      },
      controller.signal
    )
  } catch (err) {
    if (err.name !== 'AbortError') {
      ElMessage.error(err.message || '对话失败，请确认后端已启动')
      if (!assistant.content) assistant.content = '对话失败，请确认后端（8000）与 MCP server（8001）已启动。'
    }
  } finally {
    loading.value = false
    statusText.value = ''
    controller = null
    scrollBottom()
  }
}
</script>

<style scoped>
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.message-list {
  height: calc(100vh - 280px);
  min-height: 320px;
  overflow-y: auto;
  padding: 8px 4px;
}
.examples {
  color: #606266;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.message {
  display: flex;
  margin: 10px 0;
}
.message.user {
  justify-content: flex-end;
}
.bubble {
  max-width: 78%;
  padding: 10px 14px;
  border-radius: 10px;
  background: #f4f4f5;
  line-height: 1.6;
  word-break: break-word;
  white-space: pre-wrap;
}
.message.user .bubble {
  background: #ecf5ff;
}
.tools {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 8px;
}
.sources {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
}
.status {
  color: #909399;
  font-size: 13px;
  padding: 4px 2px;
}
.input-row {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  margin-top: 12px;
}
.md :deep(p) {
  margin: 0.35em 0;
}
.md :deep(blockquote) {
  margin: 0.5em 0;
  padding-left: 10px;
  border-left: 3px solid #dcdfe6;
  color: #606266;
}
</style>
