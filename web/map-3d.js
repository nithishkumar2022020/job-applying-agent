(function(root) {
  'use strict';
  function columnFeatures(cities) {
    return {type:'FeatureCollection',features:cities.map(place=>{
      const half=0.14,longitude=place.longitude,latitude=place.latitude;
      return {type:'Feature',properties:{key:place.key,city:place.city,count:place.jobs.length,height:80000+Math.sqrt(place.jobs.length)*100000},
        geometry:{type:'Polygon',coordinates:[[[longitude-half,latitude-half],[longitude+half,latitude-half],
          [longitude+half,latitude+half],[longitude-half,latitude+half],[longitude-half,latitude-half]]]}};
    })};
  }
  const currentTheme=()=>document.documentElement.dataset.theme==='dark'?'dark':'light';
  const streetStyle=theme=>'https://tiles.openfreemap.org/styles/'+(theme==='dark'?'dark':'liberty');
  const localStyle=()=>({version:8,sources:{},layers:[{id:'water',type:'background',paint:{'background-color':root.RoleAtlasMap.themePalette(currentTheme()).water}}]});
  class Scene {
    constructor(library,map,states,land,onSelect) {
      this.library=library;this.map=map;this.states=states;this.land=land;this.onSelect=onSelect;
      this.markers=[];this.labels=[];this.data={cities:[]};this.selected=null;this.online=false;
      this.theme=currentTheme();
      map.on('style.load',()=>this.layers());
      map.on('moveend',()=>this.paintMarkers());
      map.on('error',()=>{
        if(this.online)document.getElementById('mapNotice').textContent='Some live map details could not load. Turn off live details to use the bundled state map; job results are unaffected.';
      });
      this.layers();
      this.setTheme(this.theme);
    }
    layers() {
      if(!this.map.getStyle())return;
      const map=this.map;
      const palette=root.RoleAtlasMap.themePalette(this.theme);
      if(!map.getSource('ra-land'))map.addSource('ra-land',{type:'geojson',data:this.land});
      if(!map.getLayer('ra-land')&&!this.online)map.addLayer({id:'ra-land',type:'fill',source:'ra-land',paint:{'fill-color':palette.land}});
      if(!map.getSource('ra-states'))map.addSource('ra-states',{type:'geojson',data:this.states});
      if(!map.getLayer('ra-state-fill')&&!this.online)map.addLayer({id:'ra-state-fill',type:'fill',source:'ra-states',paint:{'fill-color':palette.states,'fill-opacity':0.8}});
      if(!map.getLayer('ra-state-lines'))map.addLayer({id:'ra-state-lines',type:'line',source:'ra-states',paint:{'line-color':palette.lines,'line-width':1.2,'line-opacity':0.85}});
      if(!map.getSource('ra-jobs'))map.addSource('ra-jobs',{type:'geojson',data:columnFeatures(this.data.cities)});
      if(!map.getLayer('ra-job-columns'))map.addLayer({id:'ra-job-columns',type:'fill-extrusion',source:'ra-jobs',paint:{'fill-extrusion-color':palette.columns,
        'fill-extrusion-height':['interpolate',['linear'],['zoom'],3,['get','height'],8,['*',['get','height'],0.03],13,0],
        'fill-extrusion-opacity':['interpolate',['linear'],['zoom'],3,0.9,11,0.7,13,0]}});
      if(this.online&&!map.getLayer('ra-buildings')) {
        const sources=map.getStyle().sources;
        const source=Object.keys(sources).find(key=>sources[key].type==='vector'&&String(sources[key].url||'').includes('openfreemap.org'));
        if(source)map.addLayer({id:'ra-buildings',type:'fill-extrusion',source,'source-layer':'building',minzoom:14,
          filter:['!=',['get','hide_3d'],true],paint:{'fill-extrusion-color':palette.buildings,'fill-extrusion-height':['coalesce',['get','render_height'],0],
            'fill-extrusion-base':['coalesce',['get','render_min_height'],0],'fill-extrusion-opacity':0.8}});
      }
      this.update(this.data,this.selected);
    }
    update(data,selected) {
      this.data=data;this.selected=selected;this.map.resize();
      const source=this.map.getSource('ra-jobs');if(source)source.setData(columnFeatures(data.cities));
      this.paintMarkers();
      if(!this.labels.length)for(const feature of this.states.features) {
        const bounds=[180,90,-180,-90];
        const collect=value=>{
          if(typeof value[0]==='number'){bounds[0]=Math.min(bounds[0],value[0]);bounds[1]=Math.min(bounds[1],value[1]);bounds[2]=Math.max(bounds[2],value[0]);bounds[3]=Math.max(bounds[3],value[1]);}
          else value.forEach(collect);
        };
        collect(feature.geometry.coordinates);
        const label=document.createElement('span');label.className='scene-state';label.textContent=feature.properties.name;label.setAttribute('aria-hidden','true');
        if(['Delhi','Chandigarh','Puducherry','Dadra and Nagar Haveli and Daman and Diu','Lakshadweep','Sikkim'].includes(feature.properties.name))label.classList.add('minor-state');
        this.labels.push(new this.library.Marker({element:label}).setLngLat([(bounds[0]+bounds[2])/2,(bounds[1]+bounds[3])/2]).addTo(this.map));
      }
      this.map.getContainer().classList.toggle('hide-minor-states',this.map.getZoom()<6);
    }
    paintMarkers() {
      this.markers.forEach(marker=>marker.remove());this.markers=[];
      const clusters=[];
      for(const place of this.data.cities) {
        const pixel=this.map.project([place.longitude,place.latitude]);
        const cluster=clusters.find(item=>Math.hypot(item.pixel.x-pixel.x,item.pixel.y-pixel.y)<110);
        if(cluster)cluster.places.push(place);else clusters.push({pixel,places:[place]});
      }
      for(const {places} of clusters) {
        const multiple=places.length>1,place=places[0];
        const count=new Set(places.flatMap(item=>item.jobs.map(job=>job.id))).size;
        const name=multiple?places.length+' cities':place.city;
        const button=document.createElement('button');button.className='scene-city'+(places.some(item=>item.key===this.selected)?' selected':'');
        button.textContent=name+' · '+count;button.setAttribute('aria-label',name+': '+count+' jobs');
        button.onclick=()=>{
          if(!multiple){this.onSelect(place.key);return;}
          const bounds=new this.library.LngLatBounds();places.forEach(item=>bounds.extend([item.longitude,item.latitude]));
          this.map.fitBounds(bounds,{padding:90,maxZoom:12,pitch:50,duration:0});
        };
        const longitude=places.reduce((total,item)=>total+item.longitude,0)/places.length;
        const latitude=places.reduce((total,item)=>total+item.latitude,0)/places.length;
        this.markers.push(new this.library.Marker({element:button}).setLngLat([longitude,latitude]).addTo(this.map));
      }
      this.map.getContainer().classList.toggle('hide-minor-states',this.map.getZoom()<6);
    }
    fit(data) {
      this.map.resize();
      if(!data.cities.length){this.map.jumpTo({center:[79,23],zoom:4,pitch:50,bearing:-12});return;}
      const bounds=new this.library.LngLatBounds();data.cities.forEach(place=>bounds.extend([place.longitude,place.latitude]));
      this.map.fitBounds(bounds,{padding:90,maxZoom:7,pitch:50,bearing:-12,duration:0});
    }
    setStreetDetails(enabled) {
      this.online=enabled;
      this.map.getContainer().classList.toggle('online-map-details',enabled);
      this.map.setStyle(enabled?streetStyle(this.theme):localStyle(),{diff:false});
      document.getElementById('mapNotice').textContent=enabled?'Live streets from OpenFreeMap / OpenStreetMap. Zoom into a city for roads and available 3D buildings; no office address is verified.':'Local state map in 3D · Columns encode job counts, not terrain or real buildings.';
    }
    setTheme(theme) {
      this.theme=theme;
      if(this.online){this.map.setStyle(streetStyle(theme),{diff:false});return;}
      const palette=root.RoleAtlasMap.themePalette(theme);
      for(const [layer,property,color] of [['water','background-color',palette.water],['ra-land','fill-color',palette.land],
        ['ra-state-fill','fill-color',palette.states],['ra-state-lines','line-color',palette.lines],['ra-job-columns','fill-extrusion-color',palette.columns]]) {
        if(this.map.getLayer(layer))this.map.setPaintProperty(layer,property,color);
      }
    }
    destroy() {this.map.remove();}
  }
  let scenePromise;
  async function create(onSelect) {
    if(scenePromise)return scenePromise;
    scenePromise=(async()=>{
      const library=await import('./vendor/maplibre/maplibre-gl.mjs');
      library.setWorkerUrl(new URL('vendor/maplibre/maplibre-gl-worker.mjs',document.baseURI).href);
      const [states,land]=await Promise.all(['india-states.geojson','land-110m.geojson'].map(async file=>{
        const response=await fetch('data/'+file);if(!response.ok)throw new Error('Map geometry unavailable');return response.json();
      }));
      let map;
      try {
        map=new library.Map({container:'jobMap3d',style:localStyle(),center:[79,23],zoom:4,pitch:50,bearing:-12,minZoom:3,maxZoom:18,
          canvasContextAttributes:{antialias:true},attributionControl:false});
        map.addControl(new library.NavigationControl({visualizePitch:true}),'top-left');
        map.addControl(new library.AttributionControl({compact:false,customAttribution:'States: <a href="https://www.geoboundaries.org/">geoBoundaries / DataMeet</a> CC BY 2.5 IN · Land: Natural Earth · City centres only'}));
        map.scrollZoom.enable();map.touchZoomRotate.enable();map.touchPitch.enable();map.doubleClickZoom.enable();
        await new Promise((resolve,reject)=>{
          const timer=setTimeout(()=>reject(new Error('Map rendering timed out')),15000);
          map.once('load',()=>{clearTimeout(timer);resolve();});
          map.once('error',error=>{clearTimeout(timer);reject(error.error||new Error('Map failed'));});
        });
        return new Scene(library,map,states,land,onSelect);
      } catch(error){if(map)map.remove();throw error;}
    })().catch(error=>{scenePromise=null;throw error;});
    return scenePromise;
  }
  root.RoleAtlas3D={create,columnFeatures};
  if(typeof module!=='undefined'&&module.exports)module.exports={columnFeatures};
})(typeof window!=='undefined'?window:globalThis);
