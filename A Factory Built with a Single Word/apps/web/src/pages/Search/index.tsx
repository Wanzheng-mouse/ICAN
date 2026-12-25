import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Input, List, Pagination, Segmented, Skeleton, Tag } from 'antd';
import {
  AppstoreOutlined,
  ExperimentOutlined,
  FolderOutlined,
  FundOutlined,
  HomeOutlined,
  InboxOutlined,
  SearchOutlined,
} from '@ant-design/icons';
import { SectionCard } from '@/components';
import type { SearchResult } from '@/stores/searchIndex';
import { useAdvancedPlatformSearch } from '@/api/modules';
import './Search.css';

const PAGE_SIZE = 10;
const typeIcon: Record<string, React.ReactNode> = {
  project: <FolderOutlined />,
  scene: <AppstoreOutlined />,
  report: <FundOutlined />,
  template: <ExperimentOutlined />,
};
const typeColor: Record<string, string> = { project: 'blue', scene: 'green', report: 'purple', template: 'gold' };
const typeLabel: Record<string, string> = { project: '项目', scene: '场景', report: '报告', template: '模板' };

function highlightText(text: string, query: string): React.ReactNode {
  const normalized = query.trim().toLowerCase();
  if (!normalized) return text;
  const index = text.toLowerCase().indexOf(normalized);
  if (index < 0) return text;
  return (
    <>
      {text.slice(0, index)}
      <mark className="search-highlight">{text.slice(index, index + normalized.length)}</mark>
      {text.slice(index + normalized.length)}
    </>
  );
}

export default function SearchPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const q = searchParams.get('q') ?? '';
  const [typeFilter, setTypeFilter] = useState('all');
  const [page, setPage] = useState(1);
  const searchQuery = useAdvancedPlatformSearch(q, typeFilter, page, PAGE_SIZE);
  const results: SearchResult[] = searchQuery.data?.items ?? [];
  const total = searchQuery.data?.total ?? results.length;
  const loading = searchQuery.isLoading || searchQuery.isFetching;

  useEffect(() => {
    setPage(1);
  }, [q]);

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = { ...searchQuery.data?.type_counts, all: searchQuery.data?.total ?? results.length };
    results.forEach((result) => { counts[result.type] = counts[result.type] ?? 0; });
    return counts;
  }, [results, searchQuery.data]);

  const goToResult = (item: SearchResult) => navigate(item.url);

  return (
    <div className="search-page">
      <div className="search-header">
        <h1 className="search-title">全局搜索</h1>
        <Input.Search
          defaultValue={q}
          onSearch={(value) => navigate(`/search?q=${encodeURIComponent(value.trim())}`)}
          placeholder="搜索项目、场景、报告或模板…"
          size="large"
          className="search-primary-input"
          enterButton
        />
        {q && <div className="search-meta">搜索“<strong>{q}</strong>” · 共 {total} 个结果</div>}
      </div>

      {q && (
        <div className="search-type-filter" aria-label="搜索类型筛选">
          <Segmented
            value={typeFilter}
            onChange={(value) => { setTypeFilter(String(value)); setPage(1); }}
            options={[
              { label: `全部 (${typeCounts.all ?? 0})`, value: 'all' },
              { label: `项目 (${typeCounts.project ?? 0})`, value: 'project' },
              { label: `场景 (${typeCounts.scene ?? 0})`, value: 'scene' },
              { label: `报告 (${typeCounts.report ?? 0})`, value: 'report' },
              { label: `模板 (${typeCounts.template ?? 0})`, value: 'template' },
            ]}
          />
        </div>
      )}

      <SectionCard title={q ? '结果列表' : '请输入搜索关键词'}>
        {!q.trim() ? (
          <div className="search-empty-initial">
            <SearchOutlined className="search-empty-icon" aria-hidden />
            <p>在上方搜索框输入关键词开始搜索</p>
            <div className="search-suggest-tags">
              <span>试试：</span>
              {['电商', '冷链', 'AGV', '拥堵优化', '报告'].map((text) => (
                <Tag key={text} color="blue" role="button" tabIndex={0}
                  onClick={() => navigate(`/search?q=${encodeURIComponent(text)}`)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') navigate(`/search?q=${encodeURIComponent(text)}`);
                  }}
                >{text}</Tag>
              ))}
            </div>
          </div>
        ) : loading ? (
          <Skeleton active paragraph={{ rows: 5 }} />
        ) : results.length === 0 ? (
          <div className="search-empty-result">
            <InboxOutlined className="search-empty-icon" aria-hidden />
            <p className="search-empty-title">没有找到匹配的结果</p>
            <p className="search-empty-description">可以缩短关键词，或改用行业、设备和流程名称搜索</p>
            <Button icon={<HomeOutlined />} onClick={() => navigate('/')}>返回首页</Button>
          </div>
        ) : (
          <>
            <List
              dataSource={results}
              renderItem={(item) => (
                <div className="search-result-item" onClick={() => goToResult(item)} role="button" tabIndex={0}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      goToResult(item);
                    }
                  }}
                >
                  <span className="search-icon">{typeIcon[item.type]}</span>
                  <div className="search-body">
                    <div className="search-item-title">
                      {highlightText(item.title, q)}
                      <Tag color={typeColor[item.type]} className="search-type-tag">{typeLabel[item.type]}</Tag>
                    </div>
                    <div className="search-item-desc">{highlightText(item.description, q)}</div>
                  </div>
                  <span className="search-arrow" aria-hidden>→</span>
                </div>
              )}
            />
            {total > PAGE_SIZE && (
              <Pagination current={page} pageSize={PAGE_SIZE} total={total} showSizeChanger={false}
                onChange={setPage} className="search-pagination" />
            )}
          </>
        )}
      </SectionCard>
    </div>
  );
}
