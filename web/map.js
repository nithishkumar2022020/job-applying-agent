(function(root) {
  'use strict';
  function groupJobs(jobs, allowedStates) {
    const cities=new Map(), mapped=new Set(), unplaced=[];
    for(const job of jobs) {
      const seen=new Set();
      const places=job.work_mode==='remote'?[]:job.map_locations||[];
      for(const place of places) {
        if(place.precision!=='city_centroid'||typeof place.city!=='string'||typeof place.state!=='string'||
          !Number.isFinite(place.latitude)||!Number.isFinite(place.longitude)||place.latitude<6||place.latitude>38||place.longitude<68||place.longitude>98||
          (allowedStates&&!allowedStates.includes(place.state)))continue;
        const key=place.city+' · '+place.state;
        if(seen.has(key))continue;
        seen.add(key);mapped.add(job.id);
        if(!cities.has(key))cities.set(key,{...place,key,jobs:[]});
        cities.get(key).jobs.push(job);
      }
      if(!seen.size)unplaced.push(job);
    }
    return {cities:[...cities.values()].sort((first,second)=>second.jobs.length-first.jobs.length||first.city.localeCompare(second.city)),mappedCount:mapped.size,unplaced};
  }
  function escape(value) {return String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));}
  function themePalette(theme) {
    const styles=getComputedStyle(document.documentElement);
    return Object.fromEntries(['water','land','states','lines','columns','buildings'].map(key=>[key,styles.getPropertyValue('--map-'+key).trim()]));
  }
  class JobMap {
    constructor({card}) {
      this.card=card;this.city=null;this.shown=12;this.map=null;this.markers=null;this.fitted=false;
      this.data={cities:[],mappedCount:0,unplaced:[]};this.jobs=[];
      this.threeD=null;this.threeDActive=false;
      document.getElementById('toggleMap3d').onclick=()=>this.toggle3d();
      document.getElementById('streetDetails').onchange=async event=>{
        if(!this.threeDActive&&!await this.toggle3d(true)){event.target.checked=false;return;}
        this.threeD.setStreetDetails(event.target.checked);
      };
      document.getElementById('fitMap').onclick=()=>this.fit();
      document.getElementById('clearMapCity').onclick=()=>this.select(null);
      document.getElementById('moreMapJobs').onclick=()=>{this.shown+=12;this.renderList();};
      document.getElementById('mapCities').onclick=event=>{
        const button=event.target.closest('[data-map-city]');if(button)this.select(button.dataset.mapCity);
      };
    }
    update(jobs,allowedStates) {
      this.jobs=jobs;this.data=groupJobs(jobs,allowedStates);
      if(this.city!=='unplaced'&&!this.data.cities.some(place=>place.key===this.city))this.city=null;
      if(this.city==='unplaced'&&!this.data.unplaced.length)this.city=null;
      document.getElementById('mapSummary').textContent=this.data.mappedCount+' of '+jobs.length+' filtered jobs mapped across '+this.data.cities.length+' cities · '+this.data.unplaced.length+' without a usable city pin';
      this.renderList();
      if(this.threeDActive){this.threeD.update(this.data,this.city);return;}
      try {this.initialize();this.paint();if(!this.fitted&&this.data.cities.length)this.fit();requestAnimationFrame(()=>this.map.invalidateSize());}
      catch(error){document.getElementById('mapNotice').textContent='Interactive map unavailable. Use the city buttons below; job details and filters still work.';}
    }
    initialize() {
      if(this.map)return;
      if(!root.L)throw new Error('Map library unavailable');
      this.map=root.L.map('jobMap',{scrollWheelZoom:true,touchZoom:true,doubleClickZoom:true,minZoom:3,maxZoom:12,maxBounds:[[0,55],[45,110]],maxBoundsViscosity:0.8}).setView([22.5,79],4);
      this.map.attributionControl.setPrefix('<a href="https://leafletjs.com/" target="_blank" rel="noopener noreferrer">Leaflet</a>');
      this.map.attributionControl.addAttribution('Land: <a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener noreferrer">Natural Earth</a> · City centres only');
      this.markers=root.L.layerGroup().addTo(this.map);
      this.map.on('zoomend',()=>{this.paint();this.map.getContainer().classList.toggle('hide-minor-states',this.map.getZoom()<6);});
      fetch('data/land-110m.geojson').then(response=>{if(!response.ok)throw new Error('Missing land data');return response.json();}).then(data=>{
        const palette=themePalette(document.documentElement.dataset.theme);
        this.landLayer=root.L.geoJSON(data,{style:{color:palette.lines,weight:1,fillColor:palette.land,fillOpacity:1},interactive:false}).addTo(this.map).bringToBack();
      }).catch(()=>{document.getElementById('mapNotice').textContent='Land background unavailable. City pins still work; no office precision is implied.';});
      fetch('data/india-states.geojson').then(response=>{if(!response.ok)throw new Error('Missing state data');return response.json();}).then(data=>{
        this.map.attributionControl.addAttribution('States: <a href="https://www.geoboundaries.org/">geoBoundaries / DataMeet</a> CC BY 2.5 IN');
        const palette=themePalette(document.documentElement.dataset.theme);
        this.stateLayer=root.L.geoJSON(data,{style:{color:palette.lines,weight:1.1,fillColor:palette.states,fillOpacity:0.8},
          onEachFeature:(feature,layer)=>layer.bindTooltip(escape(feature.properties.name),{permanent:true,direction:'center',className:'state-label'+(['Delhi','Chandigarh','Puducherry','Dadra and Nagar Haveli and Daman and Diu','Lakshadweep','Sikkim'].includes(feature.properties.name)?' minor-state':''),interactive:false})}).addTo(this.map);
      }).catch(()=>{document.getElementById('mapNotice').textContent='State boundaries unavailable. City pins still work; retry after reloading the page.';});
    }
    setTheme(theme) {
      const palette=themePalette(theme);
      this.landLayer?.setStyle({color:palette.lines,fillColor:palette.land});
      this.stateLayer?.setStyle({color:palette.lines,fillColor:palette.states});
      this.threeD?.setTheme(theme);
    }
    async toggle3d(force) {
      const active=force===undefined?!this.threeDActive:force;
      const button=document.getElementById('toggleMap3d');button.disabled=true;
      button.setAttribute('aria-busy','true');
      try {
        if(active){
          document.getElementById('jobMap3d').hidden=false;
          document.getElementById('jobMap').hidden=true;button.textContent='Preparing 3D…';
          if(!this.threeD)this.threeD=await root.RoleAtlas3D.create(key=>this.select(key));
          this.threeD.update(this.data,this.city);this.threeD.fit(this.data);
          document.getElementById('jobMap').hidden=true;
          document.getElementById('mapNotice').textContent='3D columns show distinct job counts, not buildings or terrain height. Drag to pan; right-drag to rotate and tilt.';
        } else {
          if(this.threeD?.online){this.threeD.setStreetDetails(false);document.getElementById('streetDetails').checked=false;}
          document.getElementById('jobMap3d').hidden=true;document.getElementById('jobMap').hidden=false;
          if(!this.map){this.initialize();this.paint();}
          requestAnimationFrame(()=>this.map.invalidateSize());
          document.getElementById('mapNotice').textContent='Local state map · No third-party map requests. Select a city pin or use the location buttons.';
        }
        this.threeDActive=active;button.textContent=active?'2D state view':'3D city view';button.setAttribute('aria-pressed',String(active));
        return true;
      } catch(error) {
        document.getElementById('jobMap3d').hidden=true;document.getElementById('jobMap').hidden=false;
        document.getElementById('mapNotice').textContent='3D rendering unavailable on this device. The 2D state map and city list remain usable.';
        return false;
      } finally {button.disabled=false;button.setAttribute('aria-busy','false');button.textContent=this.threeDActive?'2D state view':'3D city view';}
    }
    fit() {
      if(this.threeDActive){this.threeD.fit(this.data);return;}
      if(!this.map)return;
      this.map.invalidateSize();
      if(this.data.cities.length)this.map.fitBounds(this.data.cities.map(place=>[place.latitude,place.longitude]),{padding:[75,65],maxZoom:7,animate:false});
      else this.map.setView([22.5,79],4);
      this.fitted=true;
    }
    paint() {
      if(!this.map||!this.markers)return;
      this.markers.clearLayers();
      const clusters=[];
      for(const place of this.data.cities) {
        const pixel=this.map.project([place.latitude,place.longitude]);
        const cluster=clusters.find(item=>item.pixel.distanceTo(pixel)<110);
        if(cluster)cluster.places.push(place);else clusters.push({pixel,places:[place]});
      }
      for(const cluster of clusters) {
        const places=cluster.places,first=places[0],multiple=places.length>1;
        const count=new Set(places.flatMap(place=>place.jobs.map(job=>job.id))).size;
        const label=multiple?places.length+' cities':first.city;
        const latitude=places.reduce((total,place)=>total+place.latitude,0)/places.length;
        const longitude=places.reduce((total,place)=>total+place.longitude,0)/places.length;
        const marker=root.L.marker([latitude,longitude],{title:label+': '+count+' distinct jobs',alt:label+': '+count+' distinct jobs',
          icon:root.L.divIcon({className:'city-marker'+(places.some(place=>place.key===this.city)?' selected':''),html:'<span class="city-pin">'+escape(label)+'<b>'+count+'</b></span>',iconSize:[0,0]})}).addTo(this.markers);
        marker.on('click',()=>{
          if(multiple)this.map.fitBounds(places.map(place=>[place.latitude,place.longitude]),{padding:[75,65],maxZoom:12});
          else this.select(first.key);
        });
      }
    }
    select(key) {
      this.city=key;this.shown=12;this.renderList();this.paint();
      if(this.threeDActive)this.threeD.update(this.data,this.city);
    }
    renderList() {
      const selected=this.data.cities.find(place=>place.key===this.city);
      const jobs=this.city==='unplaced'?this.data.unplaced:selected?selected.jobs:this.jobs;
      document.getElementById('mapSelectionHeading').textContent=selected?selected.city+' · '+selected.state:this.city==='unplaced'?'City not confirmed':'All filtered locations';
      document.getElementById('mapCities').innerHTML='<button data-map-city="" aria-pressed="'+(!this.city)+'">All locations · '+this.jobs.length+'</button>'+this.data.cities.map(place=>'<button data-map-city="'+escape(place.key)+'" aria-pressed="'+(this.city===place.key)+'">'+escape(place.city)+' · '+place.jobs.length+'</button>').join('')+(this.data.unplaced.length?'<button data-map-city="unplaced" aria-pressed="'+(this.city==='unplaced')+'">Unpinned · '+this.data.unplaced.length+'</button>':'');
      document.getElementById('mapJobs').innerHTML=jobs.slice(0,this.shown).map(this.card).join('')||'<p class="map-empty">No jobs match these applied filters. Unconfirmed locations are not invented.</p>';
      document.getElementById('moreMapJobs').hidden=jobs.length<=this.shown;
    }
  }
  root.RoleAtlasMap={groupJobs,JobMap,themePalette};
  if(typeof module!=='undefined'&&module.exports)module.exports={groupJobs,themePalette};
})(typeof window!=='undefined'?window:globalThis);
