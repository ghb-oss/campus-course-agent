<template>
  <div>
    <el-card>
      <template #header>
        <div style="font-size: 16px; font-weight: bold">课程资料管理（RAG）</div>
      </template>

      <div class="toolbar">
        <el-upload
          :auto-upload="false"
          :show-file-list="false"
          accept=".txt,.md,.pdf"
          :on-change="handleFileChange"
        >
          <el-button type="primary" :loading="uploading">上传资料（txt/md/pdf）</el-button>
        </el-upload>
        <el-input
          v-model="keywords"
          placeholder="按文件名搜索"
          clearable
          style="width: 220px"
          @keyup.enter="load"
          @clear="load"
        />
        <el-button @click="load">查询</el-button>
      </div>

      <el-table :data="tableData" v-loading="loading" :header-cell-style="headerStyle">
        <el-table-column prop="original_name" label="文件名" min-width="220" />
        <el-table-column prop="file_type" label="类型" width="90" />
        <el-table-column label="大小" width="110">
          <template #default="{ row }">{{ formatSize(row.size) }}</template>
        </el-table-column>
        <el-table-column prop="chunk_count" label="分块数" width="90" />
        <el-table-column label="入库状态" width="110">
          <template #default="{ row }">
            <el-tag :type="row.status === 'indexed' ? 'success' : 'danger'" size="small">
              {{ row.status === 'indexed' ? '已入库' : row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="上传时间" width="180">
          <template #default="{ row }">{{ formatTime(row.create_time) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button type="danger" text bg @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="params.page"
          v-model:page-size="params.pageSize"
          :total="total"
          background
          layout="total, prev, pager, next"
          @current-change="load"
        />
      </div>
    </el-card>

    <el-card style="margin-top: 16px">
      <template #header><span style="font-weight: bold">检索测试</span></template>
      <div class="toolbar">
        <el-input
          v-model="query"
          placeholder="输入问题或关键词，验证资料检索"
          clearable
          @keyup.enter="handleSearch"
        />
        <el-button type="primary" :loading="searching" @click="handleSearch">检索</el-button>
      </div>
      <div v-if="results.length">
        <div v-for="(item, i) in results" :key="i" class="result">
          <div class="result-head">
            《{{ item.material_name }}》片段 {{ item.chunk_index }}
            <span v-if="item.score != null">· 相关度 {{ Number(item.score).toFixed(3) }}</span>
          </div>
          <div>{{ item.content }}</div>
        </div>
      </div>
      <el-empty v-else-if="searched" description="没有检索到相关片段" />
    </el-card>
  </div>
</template>

<script setup>
defineOptions({ name: 'MaterialManage' })
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  deleteMaterialApi,
  listMaterialsApi,
  searchMaterialsApi,
  uploadMaterialApi
} from '@/api/material'

const headerStyle = { backgroundColor: '#f5f7fa', color: '#333' }
const loading = ref(false)
const uploading = ref(false)
const searching = ref(false)
const searched = ref(false)
const keywords = ref('')
const query = ref('')
const tableData = ref([])
const results = ref([])
const total = ref(0)
const params = reactive({ page: 1, pageSize: 10 })

const formatSize = (size) => {
  if (!size && size !== 0) return '-'
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
const formatTime = (value) => (value ? String(value).replace('T', ' ').slice(0, 19) : '-')

const load = async () => {
  loading.value = true
  try {
    const res = await listMaterialsApi({
      page: params.page,
      page_size: params.pageSize,
      keywords: keywords.value || undefined
    })
    if (res.code === 200) {
      tableData.value = res.data?.list || []
      total.value = res.data?.total || 0
    }
  } finally {
    loading.value = false
  }
}

const handleFileChange = async (uploadFile) => {
  if (!uploadFile?.raw) return
  uploading.value = true
  try {
    const res = await uploadMaterialApi(uploadFile.raw)
    if (res.code === 200) {
      ElMessage.success(`上传并入库成功，共 ${res.data?.chunk_count ?? 0} 个分块`)
      params.page = 1
      await load()
    }
  } finally {
    uploading.value = false
  }
}

const handleDelete = (row) => {
  ElMessageBox.confirm(`确认删除资料「${row.original_name}」？`, '确认删除', {
    type: 'warning'
  }).then(async () => {
    const res = await deleteMaterialApi(row.id)
    if (res.code === 200) {
      ElMessage.success('已删除')
      await load()
    }
  })
}

const handleSearch = async () => {
  if (!query.value.trim()) return
  searching.value = true
  try {
    const res = await searchMaterialsApi(query.value.trim(), 5)
    if (res.code === 200) {
      results.value = res.data?.items || []
      searched.value = true
    }
  } finally {
    searching.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 14px;
}
.pager {
  margin-top: 12px;
  display: flex;
  justify-content: flex-end;
}
.result {
  padding: 10px 12px;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  margin-bottom: 10px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
}
.result-head {
  font-weight: bold;
  margin-bottom: 6px;
  color: #409eff;
}
</style>
