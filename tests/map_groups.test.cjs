const test=require('node:test');
const assert=require('node:assert/strict');
const {groupJobs,themePalette}=require('../web/map.js');
const {columnFeatures}=require('../web/map-3d.js');
const pune={city:'Pune',state:'Maharashtra',latitude:18.52,longitude:73.86,precision:'city_centroid'};
const noida={city:'Noida',state:'Uttar Pradesh',latitude:28.54,longitude:77.39,precision:'city_centroid'};
test('multi-city counts retain distinct jobs and do not fabricate office precision',()=>{
  const result=groupJobs([{id:'a',map_locations:[pune,noida,pune]},{id:'b',map_locations:[pune]},{id:'c'}]);
  assert.equal(result.cities.length,2);
  assert.equal(result.cities[0].jobs.length,2);
  assert.equal(result.mappedCount,2);
  assert.deepEqual(result.unplaced.map(job=>job.id),['c']);
});
test('selected states constrain pins, not only the job list',()=>{
  const result=groupJobs([{id:'a',map_locations:[pune,noida]}],['Uttar Pradesh']);
  assert.equal(result.cities.length,1);
  assert.equal(result.cities[0].city,'Noida');
});
test('remote, invalid and unverified coordinates remain unpinned',()=>{
  const jobs=[{id:'a',work_mode:'remote',map_locations:[pune]},{id:'b',map_locations:[{...pune,latitude:NaN}]},
    {id:'c',map_locations:[{...pune,longitude:0}]},{id:'d',map_locations:[{...pune,precision:'office'}]}];
  const result=groupJobs(jobs);
  assert.equal(result.cities.length,0);
  assert.equal(result.unplaced.length,4);
});
test('empty result is explicit',()=>{
  assert.deepEqual(groupJobs([]),{cities:[],mappedCount:0,unplaced:[]});
});
test('map palettes read the shared CSS geographic tokens',()=>{
  global.document={documentElement:{}};
  global.getComputedStyle=()=>({getPropertyValue:key=>' '+key+' '});
  assert.equal(themePalette('dark').water,'--map-water');
  assert.equal(themePalette('dark').states,'--map-states');
  delete global.document;
  delete global.getComputedStyle;
});
test('3D columns encode counts with closed polygons, not actual building heights',()=>{
  const data=columnFeatures([{...pune,key:'Pune',jobs:[{id:'a'},{id:'b'}]}]);
  assert.equal(data.features[0].properties.count,2);
  const ring=data.features[0].geometry.coordinates[0];
  assert.deepEqual(ring[0],ring[ring.length-1]);
  assert.ok(data.features[0].properties.height>0);
});
