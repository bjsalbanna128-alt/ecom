import request from '@/utils/request'

/**
 * 分页查询商品列表
 */
export function getProductPageList(params) {
  return request({
    url: '/api/ecommerce/products',
    method: 'get',
    params
  })
}

/**
 * 分页查询订单列表
 */
export function getOrderPageList(params) {
  return request({
    url: '/api/ecommerce/orders',
    method: 'get',
    params
  })
}

/**
 * 分页查询评价列表
 */
export function getReviewPageList(params) {
  return request({
    url: '/api/ecommerce/reviews',
    method: 'get',
    params
  })
}
