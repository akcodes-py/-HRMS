import api from './axios'

export const tenantApi = {
  list: () => api.get('/tenants/').then((res) => res.data),
}

export default tenantApi
