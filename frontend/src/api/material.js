import request from '@/utils/request'

export function listMaterialsApi(params = {}) {
  return request({ url: '/api/materials', method: 'get', params })
}

export function uploadMaterialApi(file) {
  const form = new FormData()
  form.append('file', file)
  return request({
    url: '/api/materials/upload',
    method: 'post',
    data: form,
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}

export function deleteMaterialApi(id) {
  return request({ url: `/api/materials/${id}`, method: 'delete' })
}

export function searchMaterialsApi(query, topK = 5) {
  return request({
    url: '/api/materials/search',
    method: 'get',
    params: { query, top_k: topK }
  })
}
